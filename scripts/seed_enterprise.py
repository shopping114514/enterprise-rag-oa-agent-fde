"""幂等初始化企业用户（L1/L2/L3）与多密级制度文档切片。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import get_connection, init_db


def seed_all(db_path: Path | None = None) -> None:
    target = init_db(db_path)
    conn = get_connection(target)
    try:
        for table in ["audit_logs", "oa_requests", "doc_chunks", "users"]:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM doc_chunks_fts")

        users = [
            ("u_emp_01", "林小满（市场部员工）", "MARKETING", 1, "EMPLOYEE"),
            ("u_spec_01", "陈思远（采购法务专员）", "FINANCE", 2, "SPECIALIST"),
            ("u_mgr_01", "周明辉（交付部门经理）", "DELIVERY", 3, "MANAGER"),
        ]
        conn.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?)", users)

        chunks = [
            (
                "DOC-HR-001",
                "员工差旅与费用报销制度",
                3,
                "ALL",
                1,
                "一线城市（北上广深）住宿报销上限为 500 元/晚，其他城市 350 元/晚；单笔费用超过 5,000 元须附完整电子发票与出差审批单，提交部门经理人工复核。",
            ),
            (
                "DOC-HR-002",
                "考勤与请假管理办法",
                2,
                "ALL",
                1,
                "年假与事假 3 天以内由直属主管审批，超过 3 天需部门经理加签；客户现场驻场出差期间享有每日出差补贴与调休额度。",
            ),
            (
                "DOC-FIN-002",
                "企业采购比价与供应商管理规范",
                5,
                "FINANCE",
                2,
                "单次采购金额达到 10,000 元及以上时，必须收集至少三家合格供应商书面比价单，经采购专员初核后提交部门经理审批放行，严禁拆分订单规避比价。",
            ),
            (
                "DOC-LEG-003",
                "商务合同法务合规审核要点",
                4,
                "FINANCE",
                2,
                "所有对外软件交付与保密协议（NDA）必须明确验收标准、付款节点与违约上限，盖章前须由法务专员完成条款合规审查。",
            ),
            (
                "DOC-EDU-004",
                "政企与高校考务数据安全交付规范",
                7,
                "ALL",
                2,
                "现场部署知识库与智能体时，所有敏感业务数据严禁未经脱敏上传至外部公共模型；交付上线前需完成权限隔离测试与标准样例集评测验收。",
            ),
            (
                "DOC-SEC-001",
                "核心薪酬带宽与大客户底价折扣授权表（机密）",
                1,
                "DELIVERY",
                3,
                "【L3 机密】高管薪酬带宽与年度股权激励池仅限部门经理及以上查阅；战略大客户软件授权最低底价折扣不得低于目录价 6.5 折，且须总经理书面特批。",
            ),
        ]
        conn.executemany(
            "INSERT INTO doc_chunks (doc_code, doc_title, page_no, department, security_level, content) VALUES (?, ?, ?, ?, ?, ?)",
            chunks,
        )
        conn.commit()
        print(f"[Antigravity] Seeded Enterprise RAG & OA DB at: {target}")
    finally:
        conn.close()


def seed_if_empty(db_path: Path | None = None) -> None:
    target = init_db(db_path)
    conn = get_connection(target)
    try:
        cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()
    if cnt == 0:
        seed_all(target)


if __name__ == "__main__":
    seed_all()
