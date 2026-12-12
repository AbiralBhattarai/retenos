"""Starlette app: a JSON API plus static files, bound to localhost only."""

from __future__ import annotations

import hashlib
import secrets
from importlib.resources import files

from markdown_it import MarkdownIt
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from retenos import __version__
from retenos.errors import NotFoundError, RetenosError
from retenos.service import Retenos

TOKEN_HEADER = "x-retenos-token"
_md = MarkdownIt("commonmark", {"html": False}).enable("table")


def instance_id(service: Retenos) -> str:
    """Identifies which data folder a running UI serves, without exposing the path."""
    return hashlib.sha256(str(service.settings.db_path).encode()).hexdigest()[:16]


def create_app(service: Retenos, token: str | None = None) -> Starlette:
    token = token or secrets.token_urlsafe(24)
    index_file = files("retenos.web").joinpath("static/index.html")

    async def error_handler(request: Request, exc: Exception) -> JSONResponse:
        status = 404 if isinstance(exc, NotFoundError) else 400
        return JSONResponse({"error": str(exc)}, status_code=status)

    def guard(request: Request) -> None:
        if request.method not in {"GET", "HEAD"} and request.headers.get(TOKEN_HEADER) != token:
            raise PermissionError

    def endpoint(fn):
        async def wrapped(request: Request) -> Response:
            try:
                guard(request)
            except PermissionError:
                return JSONResponse({"error": "Missing or wrong token."}, status_code=403)
            body = {}
            if request.method in {"POST", "PATCH"}:
                try:
                    body = await request.json()
                except ValueError:
                    return JSONResponse({"error": "Body must be JSON."}, status_code=400)
            result = await run_in_threadpool(fn, request, body)
            if isinstance(result, Response):
                return result
            return JSONResponse(result)

        return wrapped

    def path_int(request: Request, name: str) -> int:
        return int(request.path_params[name])

    def query_int(request: Request, name: str) -> int | None:
        value = request.query_params.get(name)
        return int(value) if value and value.isdigit() else None

    def index(request: Request, _body) -> Response:
        # Read per request so UI edits show up without restarting the server.
        html = index_file.read_text(encoding="utf-8").replace("__RETENOS_TOKEN__", token)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    def health(request: Request, _body) -> dict:
        return {"app": "retenos", "version": __version__, "instance": instance_id(service)}

    def documents(request: Request, _body) -> list:
        return service.list_documents()

    def document(request: Request, _body) -> dict:
        doc_id = path_int(request, "doc_id")
        if request.method == "DELETE":
            return service.remove_document(doc_id)
        return {**service.describe(doc_id), "difficulty": service.document_difficulty(doc_id)}

    def summaries(request: Request, _body) -> list:
        items = service.list_summaries(path_int(request, "doc_id"))
        for item in items:
            item["html"] = _md.render(item.pop("markdown"))
        return items

    def summary(request: Request, _body) -> dict:
        service.delete_summary(path_int(request, "summary_id"))
        return {"ok": True}

    def cards(request: Request, _body) -> list:
        return service.list_cards(query_int(request, "doc_id"))

    def card(request: Request, body: dict) -> dict:
        card_id = path_int(request, "card_id")
        if request.method == "DELETE":
            service.delete_card(card_id)
            return {"ok": True}
        return service.update_card(card_id, **body)

    def due(request: Request, _body) -> dict:
        return service.get_due_cards(
            query_int(request, "doc_id"), query_int(request, "limit") or 50
        )

    def review(request: Request, body: dict) -> dict:
        return service.record_review(path_int(request, "card_id"), body.get("grade", ""))

    def export(request: Request, _body) -> Response:
        fmt = request.path_params["fmt"]
        result = service.export_deck(path_int(request, "doc_id"), fmt)
        path = result["path"]
        return FileResponse(path, filename=path.replace("\\", "/").rsplit("/", 1)[-1])

    routes = [
        Route("/", endpoint(index)),
        Route("/api/health", endpoint(health)),
        Route("/api/documents", endpoint(documents)),
        Route("/api/documents/{doc_id:int}", endpoint(document), methods=["GET", "DELETE"]),
        Route("/api/documents/{doc_id:int}/summaries", endpoint(summaries)),
        Route("/api/documents/{doc_id:int}/export/{fmt}", endpoint(export)),
        Route("/api/summaries/{summary_id:int}", endpoint(summary), methods=["DELETE"]),
        Route("/api/cards", endpoint(cards)),
        Route("/api/cards/{card_id:int}", endpoint(card), methods=["PATCH", "DELETE"]),
        Route("/api/cards/{card_id:int}/review", endpoint(review), methods=["POST"]),
        Route("/api/due", endpoint(due)),
        Mount("/static", StaticFiles(packages=[("retenos.web", "static")]), name="static"),
    ]
    return Starlette(
        routes=routes,
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
        exception_handlers={RetenosError: error_handler},
    )
