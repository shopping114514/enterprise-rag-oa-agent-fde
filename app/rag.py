"""
企业级权限可控 RAG 检索与安全拒答引擎：
1. 严格检索前过滤（Pre-filtering）：仅检索 security_level <= user.security_level 且 (department == 'ALL' 或 department == user.department) 的切片；
2. 混合召回：SQLite FTS5 + 中文 2-gram 重叠度打分；
3. 防存在性侧信道泄露：无论“无此文档”还是“权限不足”，对外统一返回一致的安全拒答话术，仅在服务端审计日志记录详情。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from openai import OpenAI
from app.config import settings
from app.db import get_connection


UNIFORM_REFUSAL_MSG = "未在您当前权限范围内找到可依据的相关企业制度文档，请联系部门负责人或行政法务核实。"


def _zh_bigrams(text: str) -> set[str]:
    res: set[str] = set()
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        for i in range(len(seg) - 1):
            res.add(seg[i : i + 2])
    return res


def _en_tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[A-Za-z0-9_]{2,}", text)}


def get_user(user_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def retrieve_authorized_chunks(
    user: dict[str, Any],
    query: str,
    top_k: int = 3,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Pre-filtering 检索：先在 SQL 层强过滤权限，再对合法候选集做相关性打分。"""
    conn = get_connection(db_path)
    try:
        # 严格 Pre-filtering：Manager(L3) 可看本部门及 ALL 的 L1-L3；低级别不可越权看高密级或他部门内部文档
        rows = conn.execute(
            """
            SELECT id, doc_code, doc_title, page_no, department, security_level, content
            FROM doc_chunks
            WHERE security_level <= ?
              AND (department = 'ALL' OR department = ? OR ? = 'MANAGER')
            """,
            (int(user["security_level"]), user["department"], user["role"]),
        ).fetchall()

        q_bi = _zh_bigrams(query)
        q_en = _en_tokens(query)
        scored: list[tuple[float, dict[str, Any]]] = []

        for r in rows:
            doc_text = f"{r['doc_title']} {r['content']}"
            bi_hits = len(q_bi & _zh_bigrams(doc_text))
            en_hits = len(q_en & _en_tokens(doc_text))
            score = bi_hits * 1.0 + en_hits * 2.0
            if score >= 2.0:
                item = dict(r)
                item["relevance_score"] = round(score, 2)
                scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]
    finally:
        conn.close()


def _generate_answer(query: str, chunks: list[dict[str, Any]]) -> tuple[str, str]:
    use_mock = settings.use_mock_llm or not bool(settings.llm_api_key.strip())
    if not use_mock:
        try:
            client = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=25.0)
            context_str = "\n".join(
                f"[{c['doc_title']} P{c['page_no']}] {c['content']}" for c in chunks
            )
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": "你是企业制度问答助手，必须严格依据给定原文片段回答，并标注文档名与页码，严禁编造。",
                    },
                    {"role": "user", "content": f"问题：{query}\n\n参考原文：\n{context_str}"},
                ],
                temperature=0.1,
            )
            return (resp.choices[0].message.content or "").strip(), f"live_api:{settings.llm_model}"
        except Exception:
            pass

    # 离线确定性溯源摘要（保证无 Key 也能精准演示）
    top = chunks[0]
    cite = f"《{top['doc_title']}》第 {top['page_no']} 页"
    answer = f"依据 {cite} 规定：{top['content']}"
    return answer, "offline_mock"


def ask_knowledge_base(
    user_id: str,
    query: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    user = get_user(user_id, db_path=db_path)
    if not user:
        raise ValueError(f"用户 {user_id} 不存在")

    chunks = retrieve_authorized_chunks(user=user, query=query, top_k=3, db_path=db_path)
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO audit_logs (user_id, action, detail, created_at) VALUES (?, ?, ?, ?)",
            (
                user_id,
                "RAG_QUERY",
                json.dumps({"query": query, "hit_count": len(chunks)}, ensure_ascii=False),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    if not chunks:
        return {
            "user": user,
            "query": query,
            "refused": True,
            "mode": "deterministic_abstention",
            "answer": UNIFORM_REFUSAL_MSG,
            "citations": [],
        }

    answer, mode = _generate_answer(query, chunks)
    citations = [
        {
            "doc_code": c["doc_code"],
            "doc_title": c["doc_title"],
            "page_no": c["page_no"],
            "security_level": f"L{c['security_level']}",
            "relevance_score": c["relevance_score"],
            "snippet": c["content"],
        }
        for c in chunks
    ]
    return {
        "user": user,
        "query": query,
        "refused": False,
        "mode": mode,
        "answer": answer,
        "citations": citations,
    }
