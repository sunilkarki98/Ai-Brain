"""Local-only FastAPI dashboard for the AI Brain archive."""

from __future__ import annotations

import hmac
import os
import secrets
import tempfile
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from aibrain.archive.chatgpt import load_chatgpt_export
from aibrain.archive.hermes import import_hermes_sessions
from aibrain.archive.store import ArchiveStore, default_database_path
from aibrain.memory.memu import (
    commit_reviewed_memu_run,
    get_memory_review_files,
    list_memory_review_runs,
    prepare_memu_run,
    set_memory_review_decision,
    update_memory_review_file,
)

MAX_CHATGPT_UPLOAD_BYTES = 512 * 1024 * 1024
STATIC_DIR = Path(__file__).with_name("static")
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


class MemoryFileEdit(BaseModel):
    content: str = Field(max_length=512_000)


class MemoryDecision(BaseModel):
    track: Literal["memory", "skill"]
    name: str = Field(min_length=1, max_length=180)
    decision: Literal["approved", "rejected"]


def _format_import_result(result: dict[str, int]) -> dict[str, int]:
    return {
        **result,
        "total_conversations": int(result.get("total", result.get("total_sessions", 0))),
    }


def create_app(database_path: str | Path | None = None) -> FastAPI:
    """Create the local dashboard app. No public or remote listener is provided."""
    store = ArchiveStore(database_path or default_database_path())
    app = FastAPI(
        title="AI Brain",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.archive_store = store

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"],
    )

    @app.middleware("http")
    async def local_browser_guard(request: Request, call_next):
        host = request.url.hostname
        if host not in LOCAL_HOSTS:
            return JSONResponse({"detail": "AI Brain dashboard only accepts local connections."}, status_code=400)

        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin:
                parsed = urlsplit(origin)
                expected_host = request.headers.get("host", "").lower()
                if (
                    parsed.scheme != "http"
                    or parsed.hostname != host
                    or parsed.netloc.lower() != expected_host
                ):
                    return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
            cookie_token = request.cookies.get("csrf_token", "")
            header_token = request.headers.get("x-csrf-token", "")
            if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
                return JSONResponse({"detail": "Invalid or missing local CSRF token. Reload the dashboard."}, status_code=403)

        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", include_in_schema=False)
    async def dashboard_home():
        page = STATIC_DIR / "index.html"
        if not page.is_file():
            raise HTTPException(status_code=500, detail="Dashboard assets are missing.")
        token = secrets.token_urlsafe(32)
        html = page.read_text(encoding="utf-8").replace(
            '<meta name="csrf-token" content="">',
            f'<meta name="csrf-token" content="{token}">',
            1,
        )
        response = HTMLResponse(html)
        response.set_cookie(
            "csrf_token",
            token,
            httponly=True,
            secure=False,
            samesite="strict",
            path="/",
            max_age=60 * 60 * 8,
        )
        return response

    @app.get("/static/{asset}", include_in_schema=False)
    async def dashboard_asset(asset: str):
        if asset not in {"app.css", "app.js"}:
            raise HTTPException(status_code=404, detail="Asset not found.")
        path = STATIC_DIR / asset
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Asset not found.")
        media_type = "text/css" if asset.endswith(".css") else "text/javascript"
        return FileResponse(path, media_type=media_type)

    @app.get("/api/overview")
    async def overview():
        memory_runs = await run_in_threadpool(list_memory_review_runs, store)
        return {
            "stats": store.stats(),
            "providers": store.provider_stats(),
            "recent": store.list_conversations(limit=8),
            "memory_runs": memory_runs,
            "database_path": str(store.path),
        }

    @app.get("/api/conversations")
    async def conversations(q: str = "", provider: str | None = None, limit: int = 100):
        bounded_limit = max(1, min(int(limit), 200))
        if q.strip():
            results = store.search(q.strip(), bounded_limit, provider=provider)
            return {"query": q, "provider": provider, "results": results, "count": len(results)}
        results = store.list_conversations(limit=bounded_limit, provider=provider)
        return {"query": "", "provider": provider, "results": results, "count": len(results)}

    @app.get("/api/conversations/{provider}/{conversation_id}")
    async def conversation_detail(provider: str, conversation_id: str, limit: int = 200, offset: int = 0):
        result = store.get_conversation(
            provider,
            conversation_id,
            limit=max(1, min(int(limit), 500)),
            offset=max(0, int(offset)),
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Conversation not found in the local archive.")
        return result

    @app.post("/api/import/chatgpt")
    async def import_chatgpt(file: UploadFile = File(...)):
        filename = Path(file.filename or "chatgpt-export").name
        suffix = Path(filename).suffix.lower()
        if suffix not in {".zip", ".json"}:
            raise HTTPException(status_code=400, detail="Choose a ChatGPT .zip export or conversations.json file.")

        staging = store.path.expanduser().resolve().parent / ".imports"
        staging.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name == "posix":
            staging.chmod(0o700)
        descriptor, temp_name = tempfile.mkstemp(prefix="chatgpt-", suffix=suffix, dir=staging)
        temp_path = Path(temp_name)
        if os.name == "posix":
            os.chmod(temp_path, 0o600)
        size = 0
        try:
            with os.fdopen(descriptor, "wb") as output:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_CHATGPT_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="ChatGPT export exceeds the 512 MB upload limit.")
                    output.write(chunk)

            def perform_import():
                conversations = load_chatgpt_export(temp_path)
                inserted = 0
                unchanged = 0
                for item in conversations:
                    changed = store.import_conversation(item, source_name=filename)
                    if changed:
                        inserted += 1
                    else:
                        unchanged += 1
                return {
                    "total": len(conversations),
                    "inserted_or_updated": inserted,
                    "unchanged": unchanged,
                    "total_conversations": len(conversations),
                }

            try:
                result = await run_in_threadpool(perform_import)
            except (OSError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return result
        finally:
            temp_path.unlink(missing_ok=True)
            await file.close()

    @app.post("/api/import/hermes")
    async def import_hermes():
        try:
            result = await run_in_threadpool(import_hermes_sessions, store)
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _format_import_result(result)

    @app.post("/api/memory/prepare")
    async def prepare_memory(limit: int = 5):
        bounded_limit = max(1, min(int(limit), 10))
        try:
            result = await run_in_threadpool(prepare_memu_run, store, limit=bounded_limit)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result

    @app.get("/api/memory/runs")
    async def memory_runs():
        try:
            return {"runs": await run_in_threadpool(list_memory_review_runs, store)}
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/memory/runs/{run_id}/files")
    async def memory_files(run_id: str):
        try:
            files = await run_in_threadpool(get_memory_review_files, store, run_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"run_id": run_id, "files": files}

    @app.put("/api/memory/runs/{run_id}/files/{track}/{name}")
    async def edit_memory_file(run_id: str, track: str, name: str, body: MemoryFileEdit):
        try:
            return await run_in_threadpool(
                update_memory_review_file,
                store,
                run_id,
                track,
                name,
                body.content,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/memory/runs/{run_id}/decision")
    async def decide_memory_file(run_id: str, body: MemoryDecision):
        try:
            return await run_in_threadpool(
                set_memory_review_decision,
                store,
                run_id,
                body.track,
                body.name,
                body.decision,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/memory/runs/{run_id}/commit")
    async def commit_memory_run(run_id: str):
        try:
            return await run_in_threadpool(commit_reviewed_memu_run, store, run_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


def serve(database_path: str | Path | None = None, *, port: int = 8765) -> int:
    """Run the dashboard on loopback only."""
    if not 1024 <= int(port) <= 65535:
        raise ValueError("Dashboard port must be between 1024 and 65535.")

    try:
        import uvicorn
    except ImportError as exc:
        raise RuntimeError('Dashboard support is optional. Install it with: python -m pip install -e ".[web]"') from exc

    app = create_app(database_path)
    print(f"AI Brain dashboard: http://127.0.0.1:{port}")
    print("Local-only server. Press Ctrl+C to stop.")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0
