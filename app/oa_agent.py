"""
模拟 OA / 飞书审批流智能体（带确定性合规校验 + HITL 人工审批门禁）：
- AI 辅助解析申请内容、按企业制度校验合规性与金额红线，并生成 PENDING_APPROVAL 待审单；
- 严禁 AI 自动审批通过（ai_auto_approved 恒为 0），必须由具备 MANAGER 权限的人员人工签核。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from app.db import get_connection
from app.rag import get_user


class CreateOaRequest(BaseModel):
    applicant_id: str = Field(..., examples=["u_emp_01"])
    request_type: str = Field(..., pattern="^(EXPENSE|PROCUREMENT|CONTRACT|LEAVE)$")
    title: str = Field(..., min_length=2)
    amount: float = Field(default=0.0, ge=0.0)
    detail: str = Field(..., min_length=2)


class DecideOaRequest(BaseModel):
    approver_id: str = Field(..., examples=["u_mgr_01"])
    decision: str = Field(..., pattern="^(APPROVED|REJECTED)$")
    comment: str = Field(..., min_length=2)


def evaluate_policy_rules(req: CreateOaRequest) -> dict[str, Any]:
    """确定性企业制度合规检查（不交给大模型拍脑袋）。"""
    warnings: list[str] = []
    required_approver = "MANAGER"

    if req.request_type == "EXPENSE":
        if req.amount > 5000:
            warnings.append("单笔差旅/费用报销超过 5,000 元，须附完整电子发票及出差审批单并由部门经理复核")
        if req.amount > 20000:
            warnings.append("金额超过 20,000 元，需额外加签财务总监")
    elif req.request_type == "PROCUREMENT":
        if req.amount >= 10000:
            warnings.append("采购金额达到 10,000 元及以上，制度要求必须附三家供应商比价单")
    elif req.request_type == "CONTRACT":
        warnings.append("所有对外商务合同须先经法务条款合规初审，严禁跳过法务直接盖章")

    return {
        "rule_engine": "deterministic_oa_policy_v1",
        "required_approver_role": required_approver,
        "ai_allowed_to_auto_approve": False,
        "compliance_warnings": warnings,
    }


def submit_oa_request(req: CreateOaRequest, db_path: Path | None = None) -> dict[str, Any]:
    applicant = get_user(req.applicant_id, db_path=db_path)
    if not applicant:
        raise ValueError(f"申请人 {req.applicant_id} 不存在")

    policy = evaluate_policy_rules(req)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO oa_requests
                (applicant_id, request_type, title, amount, detail, policy_check_json, status, ai_auto_approved, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', 0, ?)
            """,
            (
                req.applicant_id,
                req.request_type,
                req.title.strip(),
                req.amount,
                req.detail.strip(),
                json.dumps(policy, ensure_ascii=False),
                now_str,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM oa_requests WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _format_row(dict(row))
    finally:
        conn.close()


def decide_oa_request(request_id: int, req: DecideOaRequest, db_path: Path | None = None) -> dict[str, Any]:
    approver = get_user(req.approver_id, db_path=db_path)
    if not approver:
        raise ValueError(f"审批人 {req.approver_id} 不存在")
    if approver["role"] != "MANAGER":
        raise PermissionError(f"越权拦截：用户 {approver['name']}({approver['role']}) 无审批放行权限，需 MANAGER 角色")

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM oa_requests WHERE id = ?", (request_id,)).fetchone()
        if not row:
            raise LookupError(f"未找到审批单 #{request_id}")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            UPDATE oa_requests
            SET status = ?, approver_id = ?, approver_comment = ?, decided_at = ?
            WHERE id = ?
            """,
            (req.decision, req.approver_id, req.comment.strip(), now_str, request_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM oa_requests WHERE id = ?", (request_id,)).fetchone()
        return _format_row(dict(updated))
    finally:
        conn.close()


def list_oa_requests(db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM oa_requests ORDER BY id DESC LIMIT 30").fetchall()
        return [_format_row(dict(r)) for r in rows]
    finally:
        conn.close()


def _format_row(row: dict[str, Any]) -> dict[str, Any]:
    row["policy_check"] = json.loads(row.pop("policy_check_json"))
    row["ai_auto_approved"] = bool(row["ai_auto_approved"])
    return row
