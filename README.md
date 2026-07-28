# MATH_RAG

面向数学论文的本地知识库与检索工作台：将 PDF 中的正文、公式候选、符号和公式逻辑组织为可追溯的数据，用于检索、审阅和跨论文比较。当前实现重点覆盖非负矩阵分解（NMF）文献，但基础流程适用于其他含大量公式的研究资料。

> 自动识别的公式、符号和跨论文映射均是**候选**，不是数学事实。只有经过人工审核且逻辑校验通过的内容，才可作为可靠的数学知识使用。

## 能做什么

- 导入文字型或扫描型 PDF，抽取正文、章节、定理、引理、定义与证明结构。
- 以 BGE-M3 向量检索、BM25 和 RRF 融合进行中英双语混合检索。
- 使用 MinerU 优先、Pix2Text 复核的公式提取流程；保留截图、来源、置信度与识别分歧。
- 将支持范围内的 LaTeX 解析为受限 AST，提取符号、公式角色和 NMF 矩阵形状约束。
- 提供公式审核、符号浏览、校验结果和跨论文符号映射的审阅 API/UI。
- 可选接入 Ollama 的 `bge-m3` 嵌入模型与 DeepSeek 生成式问答。

## 核心原则

```mermaid
flowchart LR
  pdf["PDF / 页面图像"] --> ocr["MinerU + Pix2Text"]
  ocr --> candidate["候选与证据"]
  candidate --> review["人工审核"]
  review --> logic["AST、符号与约束校验"]
  logic --> approved["已确认数学知识"]
  approved --> retrieval["检索、比较和报告"]
```

- **证据优先**：公式候选可回溯至论文、页码、截图与 OCR 来源；不会静默覆盖原始结果。
- **审核优先**：审核状态与逻辑校验状态独立。只有 `approved + valid` 才能成为正式数学前提。
- **跨论文默认隔离**：不同论文中同名变量不自动视为同一概念。映射候选基于公式角色、对象类型、张量阶数和结构约束，仍须人工批准。
- **保守解析**：不是完整 LaTeX 编译器或定理证明器；不支持或不确定的表达式会被标注，而非伪造结论。

## 快速开始

### 1. 创建环境并安装基础依赖

PowerShell：

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -r requirements.txt
```

开发与测试依赖：

```powershell
python -m pip install -r requirements-dev.txt
```

公式提取依赖按需安装。MinerU 适合论文级 PDF 解析，Pix2Text 用于本地公式识别/二次核验：

```powershell
python -m pip install -r requirements-mineru.txt
python -m pip install -r requirements-formula-ocr.txt
```

MinerU 首次运行还需要下载其模型；请按 MinerU 的安装提示选择与 `MINERU_BACKEND` 一致的模型包。模型体积较大，建议在负责导入 PDF 的机器上安装。

### 2. 可选：准备检索与生成服务

检索嵌入默认使用本地 Ollama：

```powershell
ollama serve
ollama pull bge-m3
```

复制并按需修改环境变量：

```powershell
Copy-Item .env.example .env
```

若需要 DeepSeek 问答，在 `.env` 或当前会话中设置 `DEEPSEEK_API_KEY`。未设置时，系统仍可进行检索，只是不生成润色回答。

### 3. 启动

完整本地工作台（后端、Web 前端；Docker 可选）：

```powershell
python start.py --no-docker
```

仅启动兼容的后端 API：

```powershell
$env:API_PORT = "7898"  # 可改为任意未占用端口
python -m backend.api
```

默认 API 为 `http://127.0.0.1:8000`；上例使用端口 `7898` 时，请打开 `http://127.0.0.1:7898/docs`。Windows 也可运行 `start_all.bat`。

## 公式与数学逻辑工作流

1. 导入 PDF，系统生成正文块与公式 OCR 候选。
2. 在审核界面核对 LaTeX、页图和来源，批准或拒绝候选。
3. 对已审核公式建立受限 AST、符号表与约束校验结果。
4. 跨论文比较时先生成映射候选，再由研究者审核；变量名称本身不构成合并依据。
5. 检索和报告应明确引用证据与审核状态，避免把候选表述为定理或结论。

详细需求与边界见 [MATH_LOGIC_RAG_REQUIREMENTS.md](MATH_LOGIC_RAG_REQUIREMENTS.md)。

## 主要 API

基础检索 API：

| 端点 | 方法 | 用途 |
| --- | --- | --- |
| `/api/health` | GET | 服务健康状态 |
| `/api/ingest` | POST | 导入 PDF |
| `/api/search` | POST | hybrid / vector / BM25 检索 |
| `/api/chat` | POST | 检索并可选调用 DeepSeek |
| `/api/formulas` | GET | 获取公式候选 |
| `/api/formulas/{candidate_id}` | PATCH | 审核公式候选 |

研究工作台 API 位于 `/api/v1`，包括论文、公式、符号、公式逻辑和跨论文符号映射。例如：

| 端点 | 方法 | 用途 |
| --- | --- | --- |
| `/api/v1/papers` | GET / POST | 列出或创建论文记录 |
| `/api/v1/papers/{paper_id}/formulas` | GET | 获取论文公式 |
| `/api/v1/formulas/{formula_id}/logic` | GET | 获取公式 AST、符号与校验结果 |
| `/api/v1/papers/{paper_id}/symbol-mappings` | GET | 获取映射及审核状态 |
| `/api/v1/papers/{paper_id}/symbol-mappings/candidates` | POST | 生成待审核的跨论文候选 |

运行服务后访问 `/docs` 查看完整的 OpenAPI 文档与请求模型。

## 项目结构

```text
MATH_RAG/
├── backend/                  # FastAPI、导入、检索、OCR、数学逻辑和持久化
├── web/                      # Vite 前端与公式/映射审核界面
├── frontend/                 # 兼容的静态前端资源
├── tests/                    # Python 回归测试
├── scripts/verify.ps1        # Python + 前端统一验证
├── .codex/                   # Harness Engineering 规则与架构说明
├── MATH_LOGIC_RAG_REQUIREMENTS.md
├── docker-compose.yml         # PostgreSQL、Redis、MinIO（可选）
└── start.py                  # 本地一键启动器
```

## 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `API_HOST` | `127.0.0.1` | API 监听地址 |
| `API_PORT` | `8000` | API 端口，例如 `7898` |
| `OLLAMA_BASE` | `http://localhost:11434` | Ollama 服务地址 |
| `EMBED_MODEL` | `bge-m3:latest` | 嵌入模型 |
| `DEEPSEEK_API_KEY` | 空 | 可选的 DeepSeek 密钥 |
| `FORMULA_OCR_ENABLED` | `true` | 是否生成公式候选 |
| `FORMULA_OCR_ENGINE` | `auto` | `auto` / `mineru` / `pix2text` |
| `FORMULA_OCR_SECONDARY` | `true` | MinerU 结果是否使用 Pix2Text 二次核验 |
| `MINERU_BACKEND` | `pipeline` | MinerU 本地解析后端 |

## 验证与工程护栏

本项目采用 Harness Engineering 管理数学数据的证据、审核和验证边界。开始改动前请阅读 [AGENTS.md](AGENTS.md)；架构、工作流和测试约定位于 [.codex/](.codex/README.md)。

提交前运行：

```powershell
.\scripts\verify.ps1
```

## 已知限制

- OCR 结果会受扫描质量、版式和模型影响，必须以原页和人工审核为准。
- 受限 AST 只覆盖当前实现支持的数学表达式，不能替代 LaTeX 编译、符号计算或定理证明。
- 跨论文映射是辅助审阅工具，不能自动判定概念等价。
- 第一次启用 MinerU 或 Pix2Text 可能下载较大的模型；建议预留磁盘空间并使用稳定网络。

## 贡献

欢迎通过 Issue 或 Pull Request 改进公式提取、数学语义、测试集和用户体验。涉及公式、符号或跨论文逻辑的改动，请同时提供可追溯证据、审核状态边界与正反例测试。
