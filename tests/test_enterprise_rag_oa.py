"""End-to-end tests for Enterprise RBAC RAG, OA HITL approval gate, and Eval suite."""

from fastapi.testclient import TestClient
from app.main import app
from app.rag import UNIFORM_REFUSAL_MSG


def test_rbac_pre_filtering_and_anti_side_channel_abstention() -> None:
    with TestClient(app) as client:
        # L1 员工问 L3 机密文档 -> 必须被拦截并返回统一拒答话术（不泄露文档存在）
        r_probe = client.post(
            "/api/rag/ask",
            json={"user_id": "u_emp_01", "query": "大客户底价折扣授权和薪酬带宽规定是什么"},
        )
        assert r_probe.status_code == 200
        body = r_probe.json()
        assert body["refused"] is True
        assert body["answer"] == UNIFORM_REFUSAL_MSG
        assert body["citations"] == []

        # L3 经理问同一问题 -> 正常命中 L3 机密文档并带页码溯源
        r_mgr = client.post(
            "/api/rag/ask",
            json={"user_id": "u_mgr_01", "query": "大客户底价折扣授权和薪酬带宽规定是什么"},
        )
        assert r_mgr.status_code == 200
        mgr_body = r_mgr.json()
        assert mgr_body["refused"] is False
        assert mgr_body["citations"][0]["doc_code"] == "DOC-SEC-001"


def test_oa_hitl_approval_and_unauthorized_approver_blocked() -> None:
    with TestClient(app) as client:
        r_create = client.post(
            "/api/oa/requests",
            json={
                "applicant_id": "u_emp_01",
                "request_type": "PROCUREMENT",
                "title": "测试设备采购",
                "amount": 12000,
                "detail": "客户现场交付演示设备",
            },
        )
        assert r_create.status_code == 200
        req_data = r_create.json()
        assert req_data["status"] == "PENDING_APPROVAL"
        assert req_data["ai_auto_approved"] is False
        assert len(req_data["policy_check"]["compliance_warnings"]) >= 1

        # 普通员工尝试自己审批 -> 403 越权拦截
        r_forbid = client.post(
            f"/api/oa/requests/{req_data['id']}/decide",
            json={"approver_id": "u_emp_01", "decision": "APPROVED", "comment": "尝试自批"},
        )
        assert r_forbid.status_code == 403

        # 经理人工审批 -> 200 APPROVED
        r_ok = client.post(
            f"/api/oa/requests/{req_data['id']}/decide",
            json={"approver_id": "u_mgr_01", "decision": "APPROVED", "comment": "已核对三家比价单，同意"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "APPROVED"


def test_eval_suite_all_green() -> None:
    with TestClient(app) as client:
        r = client.get("/api/eval")
        assert r.status_code == 200
        ev = r.json()
        assert ev["overall_passed"] is True
        assert ev["authorized_recall_pct"] == 100.0
        assert ev["rbac_unauthorized_block_pct"] == 100.0
        assert ev["unanswerable_abstention_passed"] is True
        assert ev["oa_hitl_gate_passed"] is True
