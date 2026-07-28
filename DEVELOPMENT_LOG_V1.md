# Math RAG V1 开发日志

_项目：面向非负矩阵分解（NMF）文献的可追溯算法知识库｜日期：2026-07-15｜状态：需求已确认，待进入实现_

---

## 📋 项目结论

第一版构建一个本地优先、单用户的 Web 工作台：将 20–30 篇 NMF PDF 拆解为可审核的公式、算法卡片、理论卡片和算法关系；当导入一篇新论文时，系统以中文给出其历史关联、算法差异、推导谱系及待核查事项。

系统的首要原则是 **证据可回溯，关键公式人工确认**。它不以自动生成看似合理的综述为目标，而以减少人工阅读、比对和定位原文的时间为目标。

| 项目项 | V1 决定 |
| --- | --- |
| 研究领域 | 非负矩阵分解及其整个方法谱系 |
| 文献规模 | 首期 20–30 篇 PDF，后续可增量导入 |
| 用户模式 | 单用户、本地部署 |
| 输出语言 | 中文 |
| 知识重点 | 目标函数、约束、算法更新规则、优化范式、收敛/下降性质 |
| 审核模式 | AI 提取候选，人工审核后正式入库 |
| 部署优先级 | 本地解析、存储、检索；外部模型仅作可替换的可选能力 |
| 硬件约束 | NVIDIA RTX 4070 Laptop GPU；GPU 任务按队列串行执行 |

> ⚠️ **边界：** V1 可以分析和解释论文中的推导依赖，但不声明自动证明新定理或新算法收敛性。未经审核的内容只能作为候选，不能作为知识库事实或推导前提。

## 🎯 产品范围

### 核心问题

研究者面对一篇新的 NMF 论文时，应能在一个界面中获得以下结果：

1. 该论文使用的模型、目标函数、约束与更新规则是什么
2. 它与历史 NMF 方法最接近的工作有哪些，分别在哪些维度相近
3. 它继承、替换、扩展或修改了哪些已有算法组件
4. 其关键结论依赖哪些前提、公式、定理或前人工作
5. 每一个判断对应的论文、页码、公式号、坐标和截图是什么

### V1 功能清单

| 功能域 | V1 包含 | 产物 |
| --- | --- | --- |
| PDF 导入 | 上传、校验、分页渲染、后台处理、失败重试 | 原 PDF、页面图、处理状态 |
| 结构解析 | 标题、正文、公式区域、算法块、参考文献、页码坐标 | 结构化论文草稿 |
| 公式审核 | LaTeX 候选、截图、双路径识别比对、人工编辑 | 已确认标准 LaTeX |
| 算法知识 | 目标函数、约束、变量、更新规则、优化范式、理论保证 | 算法卡片 |
| 关系知识 | 继承、替换、加入正则、近端化、变量分裂、理论强化等 | 带证据的算法关系 |
| 混合检索 | 关键词、语义、公式上下文、已审核关系 | 可解释的候选排序 |
| 新论文分析 | 中文结构化报告与证据链 | 分析报告草稿 |
| 人工审核 | 候选、已确认、待定、已拒绝及审计记录 | 可控知识库版本 |

### V1 不包含

- 自动严格形式化证明
- 对任意扫描 PDF 的零错误公式恢复
- 自动判定“全球首次创新”
- 多用户、角色权限与协同审核
- 全网持续爬取、自动下载和大规模文献综述
- 大规模分布式任务调度或图数据库

## 🏗️ 系统架构

V1 采用模块化单体：前端、业务 API、异步 Worker 和数据服务在同一台机器上运行，但每个模块保持可独立替换的边界。推荐在 Windows 的 WSL2 环境中用 Docker Compose 编排，以降低 GPU 解析依赖的环境复杂度。

```mermaid
flowchart TB
    accTitle: V1 本地系统架构
    accDescr: 单用户从浏览器操作论文审核与新论文分析，FastAPI 调度 GPU 解析任务，并将证据、结构化知识和检索结果分别保存到本地存储。

    researcher([研究者]) --> web[Web 审核工作台]
    web --> api[FastAPI 业务 API]

    subgraph workers [异步处理]
        queue[Redis 与 RQ]
        parser[PDF 与公式解析 Worker]
        extractor[知识抽取 Worker]
        analyzer[检索与中文分析 Worker]
    end

    subgraph storage [本地数据]
        postgres[(PostgreSQL 与 pgvector)]
        objects[(MinIO 对象存储)]
    end

    api --> queue
    queue --> parser
    parser --> extractor
    extractor --> analyzer
    parser --> objects
    parser --> postgres
    extractor --> postgres
    analyzer --> postgres
    api --> postgres
    api --> objects

    classDef application fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef worker fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef data fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d

    class web,api application
    class queue,parser,extractor,analyzer worker
    class postgres,objects data
```

### 前端组件

| 层级 | 选型 | 职责 |
| --- | --- | --- |
| Web 框架 | Next.js + React + TypeScript | 页面、路由、交互和本地开发体验 |
| PDF 展示 | PDF.js / React-PDF | 原始页面渲染、坐标定位、截图对照 |
| 公式编辑 | MathLive + KaTeX | 编辑、校验与预览标准 LaTeX |
| 数据请求 | TanStack Query | 缓存、轮询后台任务状态、失效刷新 |
| 审核表格 | TanStack Table | 筛选、批量审核、候选对比 |
| 关系图 | React Flow | 算法谱系与证据边浏览 |
| 基础界面 | shadcn/ui + Radix UI | 可访问的表单、弹窗、标签和布局 |

### 后端组件

| 层级 | 选型 | 职责 |
| --- | --- | --- |
| API | FastAPI | 论文、审核、检索、分析报告的 API 边界 |
| 后台任务 | Redis + RQ | 解析、重试、进度与 GPU 串行调度 |
| 主数据库 | PostgreSQL | 论文、知识卡片、关系、审核版本和审计日志 |
| 向量检索 | pgvector | 文本、算法描述、公式上下文的语义检索 |
| 文件存储 | MinIO | PDF、页面图、公式裁剪图、解析中间产物 |
| 文献结构 | PyMuPDF + GROBID + Docling/MinerU | 坐标、学术结构、版面顺序的交叉解析 |
| 数学公式 | MinerU 公式能力 + Pix2Tex 复核 | 公式区域识别与 LaTeX 候选交叉验证 |

## 🔄 论文处理与审核流程

解析管线遵循“原始证据不可变、AI 结果可覆盖、人工确认可版本化”的规则。GPU 模型只在 Worker 中运行，同一时刻只执行一个 GPU 密集任务，避免 8GB 级显存的竞争。

```mermaid
flowchart TB
    accTitle: 论文解析审核流程
    accDescr: PDF 经结构解析和公式双路径识别后生成候选知识，由人工审核决定其是否能进入正式知识库，并支持后续新论文分析。

    upload([上传 PDF]) --> archive[保存原 PDF 与页图]
    archive --> layout[解析结构与页面坐标]
    layout --> formula[识别公式与算法块]
    formula --> compare{双路径结果一致？}
    compare -->|是| candidate[生成候选卡片与关系]
    compare -->|否| warning[标红并要求公式审核]
    warning --> candidate
    candidate --> review{人工审核通过？}
    review -->|通过| approved[写入已确认知识库]
    review -->|待定或拒绝| pending[保留候选与审核意见]
    approved --> retrieval[用于检索与新论文分析]

    classDef source fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef process fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef decision fill:#fef9c3,stroke:#ca8a04,stroke-width:2px,color:#713f12
    classDef accepted fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef caution fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d

    class upload source
    class archive,layout,formula,candidate,retrieval process
    class compare,review decision
    class approved accepted
    class warning,pending caution
```

### 公式质量门槛

| 公式类型 | 自动候选 | 人工确认 | 可用于正式推导 |
| --- | --- | --- | --- |
| 正文说明公式 | 可以 | 建议 | 仅确认后 |
| 目标函数 | 可以 | 必须 | 仅确认后 |
| 约束条件 | 可以 | 必须 | 仅确认后 |
| 更新规则 | 可以 | 必须 | 仅确认后 |
| 定理、引理和条件 | 可以 | 必须 | 仅确认后 |
| 两个识别器不一致 | 可以，但标红 | 必须 | 否 |

每个公式须保存以下不可缺失的证据字段：PDF 标识、页码、页面坐标、原始裁剪图、识别引擎与版本、原始 LaTeX 候选、人工修订后的标准 LaTeX、置信度与审核状态。

## 🧱 知识模型

知识库不按“段落”作为唯一粒度，而是将论文拆解为可复核的知识单元。`Evidence` 是所有可用于回答、关系和推导的根证据；每项已确认知识至少关联一条证据。

```mermaid
erDiagram
    accTitle: V1 核心知识模型
    accDescr: 论文、证据、公式、算法卡片、算法关系和审核记录之间的核心关系；所有可用结论均可回溯至论文证据。

    PAPER ||--o{ EVIDENCE : "contains"
    PAPER ||--o{ ALGORITHM_CARD : "describes"
    EVIDENCE ||--o{ FORMULA : "supports"
    EVIDENCE ||--o{ ALGORITHM_CARD : "grounds"
    ALGORITHM_CARD ||--o{ ALGORITHM_RELATION : "source"
    ALGORITHM_CARD ||--o{ ALGORITHM_RELATION : "target"
    EVIDENCE ||--o{ ALGORITHM_RELATION : "justifies"
    EVIDENCE ||--o{ REVIEW_RECORD : "reviewed by"

    PAPER {
        uuid id PK "论文标识"
        string title "标题"
        string year "年份"
        string status "处理状态"
    }

    EVIDENCE {
        uuid id PK "证据标识"
        uuid paper_id FK "所属论文"
        int page_no "页码"
        jsonb bbox "页面坐标"
        string kind "文本或截图"
    }

    FORMULA {
        uuid id PK "公式标识"
        uuid evidence_id FK "原文证据"
        text latex_raw "识别 LaTeX"
        text latex_verified "确认 LaTeX"
        string review_status "审核状态"
    }

    ALGORITHM_CARD {
        uuid id PK "算法标识"
        uuid paper_id FK "来源论文"
        string name "算法名称"
        string method_family "优化范式"
        string review_status "审核状态"
    }

    ALGORITHM_RELATION {
        uuid id PK "关系标识"
        uuid source_id FK "源算法"
        uuid target_id FK "目标算法"
        string relation_type "关系类型"
        string review_status "审核状态"
    }

    REVIEW_RECORD {
        uuid id PK "审核标识"
        uuid evidence_id FK "审核对象"
        string decision "审核结论"
        text note "修订说明"
    }
```

### 算法卡片字段

| 字段组 | 最低要求 |
| --- | --- |
| 身份 | 算法名、别名、论文、年份、NMF 变体 |
| 数学模型 | 目标函数、损失项、正则项、约束、变量定义 |
| 求解过程 | 更新顺序、每个子问题、更新公式、步长/超参数 |
| 方法归类 | MU、ALS、HALS、PGD、近端、MM、ADMM、BCD 等 |
| 理论属性 | 单调下降、收敛、复杂度、适用条件及证据 |
| 差异说明 | 相比前作保留、替换和新增的组件 |
| 证据与审核 | 证据定位、置信度、状态、人工修订与原因 |

### 算法关系枚举

| 关系类型 | 含义 |
| --- | --- |
| `inherits_framework` | 继承基础模型或交替优化框架 |
| `replaces_solver` | 替换某个子问题的求解器 |
| `adds_regularizer` | 在目标函数中加入正则项或惩罚项 |
| `adds_constraint` | 新增硬约束或可行域限制 |
| `uses_proximal_step` | 引入近端项、近端算子或近端更新 |
| `uses_variable_splitting` | 通过变量分裂重写问题 |
| `uses_admm` | 用 ADMM 求解分裂后的子问题 |
| `uses_mm_auxiliary_function` | 使用 MM 或辅助函数导出更新 |
| `strengthens_guarantee` | 增强下降、收敛或适用条件结论 |
| `specializes_to` | 将一般方法限制到一个特例 |
| `extends_to` | 推广至新的损失、数据、约束或应用场景 |

## 🖥️ Web 页面与用户流程

| 页面 | 用户行为 | 系统反馈 | V1 验收重点 |
| --- | --- | --- | --- |
| 文献库 | 上传和筛选论文 | 解析进度、失败原因、审核完成度 | 能定位每篇论文的处理状态 |
| PDF 对照审核 | 点击文本/公式/算法块并编辑 | PDF 页码、坐标、截图、LaTeX 预览 | 原文与候选结果双向定位 |
| 算法卡片 | 审核目标函数和更新规则 | 字段级证据与版本记录 | 关键字段不可无证据确认 |
| 关系图 | 浏览或确认算法关系 | 关系说明、证据和审核状态 | 每条边可打开原文依据 |
| 新论文分析 | 导入新 PDF 并查看报告 | 相似工作、谱系、差异、待核查项 | 结论区分事实与候选推断 |

### 新论文中文报告模板

1. 论文问题定义：NMF 变体、目标函数、约束和应用背景
2. 算法拆解：逐变量描述更新规则，并标注优化范式
3. 历史方法对照：模型、算法、理论、应用四个维度分别匹配
4. 推导谱系：继承步骤、改动点、前置条件与新增步骤
5. 证据索引：论文、页码、公式/算法/定理编号、截图链接
6. 待核查项：低置信度公式、未审核关系、模型推断及理由
7. 研究假设：可探索的组合方向；必须显式标为假设，不得混入文献事实

## 🔌 API 边界

V1 使用 REST API；耗时分析通过 SSE 或轮询回传进度。单用户本地模式暂不要求复杂认证，但 API 层仍保留身份扩展点。

| API 域 | 代表操作 | 说明 |
| --- | --- | --- |
| `papers` | 上传、列表、详情、重新解析 | 管理 PDF 与处理生命周期 |
| `jobs` | 状态、日志、重试 | 暴露异步任务进度和失败原因 |
| `evidence` | 获取页码、坐标、截图 | 支撑所有证据回溯 |
| `formulas` | 查看、编辑、确认、拒绝 | 管理公式版本与审核状态 |
| `algorithms` | 创建、编辑、审核卡片 | 管理 NMF 算法知识单元 |
| `relations` | 建立、确认、拒绝关系 | 管理算法谱系的可审核边 |
| `search` | 混合检索与重排序 | 返回结果、匹配理由与证据 |
| `analysis` | 发起新论文分析、读取报告 | 输出中文结构化分析结果 |

## ⚙️ 本地部署与运行约束

### 推荐运行环境

| 资源 | 建议 |
| --- | --- |
| 操作系统 | Windows + WSL2（Ubuntu） |
| 容器编排 | Docker Compose |
| GPU | NVIDIA RTX 4070 Laptop，CUDA 可用 |
| GPU 策略 | 单个 GPU 密集 Worker 串行消费任务 |
| 数据库 | PostgreSQL + pgvector |
| 文件存储 | MinIO 本地卷 |
| 队列 | Redis + RQ |
| 网络 | 默认仅绑定本机；不暴露公网端口 |

### 本地优先的数据策略

- 原始 PDF、页图、公式截图、提取中间产物和审核数据均留在本地
- 若使用外部中文 LLM，只发送用户选定的少量证据片段和结构化上下文
- 外部 LLM 输出默认是候选解释，不能越过审核流程写入正式知识库
- 每次重新解析或人工修改必须创建版本，禁止覆盖原始解析结果

## ✅ V1 验收标准

### PDF 与公式

- [ ] 可导入 20–30 篇 NMF PDF 并显示每篇处理状态
- [ ] 每个公式候选可定位到 PDF 页码、坐标和原始截图
- [ ] 目标函数、约束、更新规则、定理/引理均支持人工编辑标准 LaTeX
- [ ] 关键公式未确认时，系统禁止将其作为正式关系或推导依据
- [ ] 两个公式识别路径不一致时，系统自动标记为待审核

### 知识与关系

- [ ] 已审核算法卡片能记录模型、更新规则、优化范式、理论属性和证据
- [ ] 已审核关系均有关系类型、说明和至少一条原文证据
- [ ] 能检索“使用近端步骤”“加入稀疏正则”“使用 ADMM”等方法族
- [ ] 能从一个算法卡片追踪其直接前作和直接后续关系

### 新论文分析

- [ ] 可为新 NMF PDF 输出中文结构化分析报告
- [ ] 报告按模型、算法、理论和应用分别给出相似工作
- [ ] 报告中的事实性结论提供证据索引
- [ ] 模型的推断、低置信度结论和待审核公式被显式区分
- [ ] 用户可将报告中的候选卡片或关系送入审核，而非自动正式入库

## 🚧 实施顺序

| 阶段 | 目标 | 完成标志 |
| --- | --- | --- |
| 0. 技术验证 | 用 3 篇代表性 NMF PDF 验证本地公式/版面质量 | 选定默认解析链与人工修订成本 |
| 1. 数据底座 | 搭建存储、论文、证据、公式和审核版本模型 | PDF 与页面证据可持久化浏览 |
| 2. 审核工作台 | 完成 PDF 对照、公式编辑、算法卡片审核 | 能人工确认一篇论文的核心算法 |
| 3. 关系与检索 | 建立关系审核、混合检索、算法图 | 能追溯已审核方法的演化关系 |
| 4. 新论文分析 | 生成中文报告、对比与谱系 | 能完成一次人工可审查的新论文分析 |
| 5. 质量回归 | 用全部首期论文回归测试 | 数据、证据和报告满足验收标准 |

## ⚠️ 主要风险与应对

| 风险 | 影响 | V1 应对 |
| --- | --- | --- |
| 数学 OCR 出错 | 错误公式会污染后续推导 | 双路径识别、关键公式强制审核、保留截图 |
| 双栏 PDF 顺序错乱 | 错误关联公式和正文 | 使用坐标证据，人工在审核页修订结构 |
| 符号在论文间同名异义 | 错误地建立算法相似性 | 算法卡片记录变量语义、维度和约束，不只存 LaTeX |
| LLM 过度推断 | 伪造历史关系或创新点 | 仅允许证据支撑的事实，推断另列并标注 |
| 4070 显存不足 | 任务失败或速度不稳定 | GPU Worker 串行、按页处理、模型可替换 |
| 过早复杂化 | 延迟验证核心价值 | 不上微服务、Neo4j、多人协作和全网爬取 |

## 📝 下一步决策

在开始编码前，先完成阶段 0：选取三篇具有代表性的 PDF（较早期经典算法、含复杂更新规则的论文、CSSNMF 或近端优化相关论文），对比本地解析链的公式质量、页码定位质量和人工修订时间。该结果将决定默认解析器组合和质量阈值。

随后按“数据底座 → 审核工作台 → 关系检索 → 新论文分析”的顺序开发。第一批进入正式知识库的内容只应包含经过人工确认的算法卡片和关系。

## 📋 第一轮开发记录

_完成日期：2026-07-15｜状态：数据底座与最小审核入口已完成_

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 论文持久化 | 已完成 | 保存 PDF 文件信息、哈希、页数和处理状态 |
| 公式证据与版本 | 已完成 | 保存原始 LaTeX、人工确认 LaTeX、识别器信息、置信度与版本 |
| 审核记录 | 已完成 | 确认、待定、拒绝均创建不可覆盖的审核记录 |
| 研究工作台 API | 已完成 | 提供论文上传、论文列表、公式候选与公式审核接口 |
| Web 审核入口 | 已完成 | 可导入 PDF、手工录入公式候选、确认/待定/拒绝 |
| 本地基础设施配置 | 已完成 | 提供 PostgreSQL、Redis、MinIO 的 Compose 配置 |
| 自动公式解析 | 未开始 | 下一轮接入 PyMuPDF、版面检测和双路径公式识别 |
| PDF 原页对照 | 未开始 | 依赖页面渲染、坐标与公式裁剪图的解析产物 |

> 📌 **实现说明：** 研究数据层支持 PostgreSQL；在未配置 `RESEARCH_DATABASE_URL` 时使用本地 SQLite 文件作为开发与烟雾测试回退。正式开发环境应通过 `docker compose up -d` 启动 PostgreSQL、Redis 与 MinIO，并在 `.env` 中配置 PostgreSQL 地址。

### 本轮验证

- Web 前端生产构建通过：`npm run build`
- 研究数据层的公式审核版本测试已加入：`tests/test_research_store.py`
- 后端模块已完成 Python 编译检查
- 增加 `start.py` 一键本地启动脚本：协调依赖、Docker 数据服务、API 与 Web 工作台

---

## 🔗 参考资料

[^1]: FastAPI. “FastAPI Documentation.” https://fastapi.tiangolo.com/
[^2]: PostgreSQL Global Development Group. “PostgreSQL Documentation.” https://www.postgresql.org/docs/
[^3]: pgvector. “Open-source vector similarity search for Postgres.” https://github.com/pgvector/pgvector
[^4]: MinIO. “MinIO Object Store Documentation.” https://min.io/docs/
[^5]: RQ. “RQ: Simple job queues for Python.” https://python-rq.org/
[^6]: GROBID. “Machine Learning Software for Extracting, Parsing and Re-structuring Raw Documents.” https://grobid.readthedocs.io/
[^7]: PyMuPDF. “PyMuPDF Documentation.” https://pymupdf.readthedocs.io/
[^8]: Docling. “Docling Documentation.” https://docling-project.github.io/docling/
[^9]: MinerU. “MinerU: PDF to Markdown and JSON.” https://github.com/opendatalab/MinerU
[^10]: Pix2Text. “Pix2Text: An Open-Source Python Tool for OCR.” https://github.com/breezedeus/Pix2Text

_最后更新：2026-07-15｜维护者：项目负责人_
