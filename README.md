# Enterprise-RAG-OA-Agent-FDE（Antigravity Edition）

> **实现版本**：`Antigravity Edition (v1.0.0-antigravity)`  
> **企业级权限可控知识库 RAG + 模拟 OA 审批流智能体（含自动化 Eval 评测看板）**  
> 面向通用企业级 FDE（前沿部署工程师 / AI 场景落地工程师）交付场景构建的零 Docker 生产级原型。

## 解决哪些真实企业痛点？
1. **部门文档越权与幻觉**：企业内部合同、采购、费控与制度文档密级不同，传统 RAG 容易让低权限员工搜出机密条款，或知识库没收录时胡乱编造。
2. **办公审批流落地难**：业务方想用自然语言查制度、提采购/报销申请并校验合规性，但高危审批动作绝不能交给 AI 自动放行。
3. **交付效果无法量化验收**：内置自动化 Eval 评测引擎，一键量化输出**越权拦截率、检索召回率、安全拒答率与审批门禁合规率**。

## 核心特性
- **多部门 + 密级 RBAC 检索前强过滤（Pre-filtering）**：支持切换 `L1 普通员工` / `L2 业务专员` / `L3 部门经理`，无权文档在检索前即被过滤；无权限与未收录统一安全拒答（防存在性侧信道泄露）。
- **混合知识库检索 + 原文页码溯源**：SQLite FTS5 + 中文 2-gram 混合打分，回答强制附带文档标题与页码依据。
- **模拟 OA 审批流 Agent（HITL 人工审批门禁）**：自动按制度校验金额上限与合规条款并创建 `PENDING_APPROVAL` 申请单，严禁 AI 自动审批通过，必须由 L3 经理人工签核。
- **一键运行 Eval 评测与 4 标签页 Web 交付台**：支持实时切换身份测试越权拦截、体验 OA 审批流与查看 Eval 指标。

## 运行效果预览

![Enterprise-RAG-OA-Agent-FDE Web Console](docs/screenshots/demo.png)

## 快速开始

```bash
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --port 8003
# 浏览器打开 http://127.0.0.1:8003
```
