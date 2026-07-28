# 架构边界

```mermaid
flowchart LR
  pdf["PDF / 页图"] --> ocr["公式识别：MinerU + Pix2Text"]
  ocr --> candidate["候选与证据"]
  candidate --> review["人工审核"]
  review --> logic["AST / 符号 / 校验 / 映射"]
  logic --> approved["已确认数学知识"]
  approved --> retrieval["检索、对比与报告"]
```

| 模块 | 职责 | 禁止事项 |
| --- | --- | --- |
| `backend/pdf_loader.py` | PDF 文本与 OCR 兜底 | 不写入数学事实 |
| `backend/formula_ocr.py` | 公式候选、截图、识别分歧 | 不直接确认公式 |
| `backend/math_logic.py` | 受限 AST、符号、维度检查 | 不宣称定理证明或全 LaTeX 覆盖 |
| `backend/research_store.py` | 证据、公式、符号、映射的版本化持久化 | 不将候选隐式升级为确认状态 |
| `backend/research_api.py` | 审核工作台 REST API | 不绕开存储层写数据 |
| `backend/rag_core.py` | 导入、分块、检索协调 | 不将未审核逻辑当正式事实 |
| `web/src/views/ReviewView.tsx` | 人工确认公式与跨论文映射 | 不在前端自行推断数学关系 |

## 数据状态流

`candidate → pending / approved / rejected` 是审核状态；逻辑校验状态 `valid / warning / failed / not_supported` 是独立维度。只有 `approved + valid` 的对象可成为正式数学前提。

