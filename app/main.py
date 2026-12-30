"""FastAPI 主入口（Antigravity Edition）：企业 RBAC 知识库 RAG + OA 审批流 + Eval 看板。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.db import get_connection, init_db
from app.evaluator import run_enterprise_eval
from app.oa_agent import CreateOaRequest, DecideOaRequest, decide_oa_request, list_oa_requests, submit_oa_request
from app.rag import ask_knowledge_base
from scripts.seed_enterprise import seed_if_empty


class AppError(Exception):
    def __init__(self, error_code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_if_empty()
    yield


app = FastAPI(
    title="Enterprise-RAG-OA-Agent-FDE (Antigravity Edition)",
    description="企业级权限可控知识库 RAG + 模拟 OA 审批流智能体（含自动化 Eval 评测）",
    version="1.0.0-antigravity",
    lifespan=lifespan,
)

STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"ok": False, "error_code": exc.error_code, "message": exc.message})


class AskRequest(BaseModel):
    user_id: str = Field(..., examples=["u_emp_01"])
    query: str = Field(..., min_length=2)


@app.get("/", include_in_schema=False)
def serve_ui() -> FileResponse:
    return FileResponse(STATIC_INDEX)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "edition": settings.edition, "version": "1.0.0-antigravity"}


@app.get("/api/users")
def list_users() -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY security_level ASC").fetchall()]
    finally:
        conn.close()


@app.get("/api/docs")
def list_docs() -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        return [dict(r) for r in conn.execute("SELECT id, doc_code, doc_title, page_no, department, security_level FROM doc_chunks ORDER BY security_level ASC").fetchall()]
    finally:
        conn.close()


@app.post("/api/rag/ask")
def api_rag_ask(req: AskRequest) -> dict[str, Any]:
    try:
        return ask_knowledge_base(req.user_id, req.query)
    except ValueError as exc:
        raise AppError("USER_NOT_FOUND", str(exc), status_code=404) from exc


@app.get("/api/oa/requests")
def api_list_oa() -> list[dict[str, Any]]:
    return list_oa_requests()


@app.post("/api/oa/requests")
def api_create_oa(req: CreateOaRequest) -> dict[str, Any]:
    try:
        return submit_oa_request(req)
    except ValueError as exc:
        raise AppError("INVALID_REQUEST", str(exc), status_code=400) from exc


@app.post("/api/oa/requests/{request_id}/decide")
def api_decide_oa(request_id: int, req: DecideOaRequest) -> dict[str, Any]:
    try:
        return decide_oa_request(request_id, req)
    except PermissionError as exc:
        raise AppError("FORBIDDEN_APPROVAL", str(exc), status_code=403) from exc
    except LookupError as exc:
        raise AppError("REQUEST_NOT_FOUND", str(exc), status_code=404) from exc
    except ValueError as exc:
        raise AppError("INVALID_APPROVER", str(exc), status_code=400) from exc


@app.get("/api/eval")
def api_eval() -> dict[str, Any]:
    return run_enterprise_eval()
