/**
 * 与后端 FastAPI 同步的类型定义
 * 后端路径: backend/api.py
 */

// ============ 通用 ============
export interface HealthStatus {
  ok: boolean
  rag_empty: boolean
  deepseek: { status: string; model: string; [k: string]: any }
  rerank: {
    enabled: boolean
    model: string
    loaded: boolean
    load_error: string | null
  }
  stats: RagStats
}

// ============ RAG 状态 ============
export interface RagStats {
  empty: boolean
  documents: number
  sources?: string[]
  chunks: number
  total_chars?: number
  structures: number
  structure_types?: Record<string, number>
}

export interface Source {
  name: string
  chunks: number
}

// ============ 检索 ============
export type SearchMode = 'hybrid' | 'vector' | 'bm25'

export interface SearchHit {
  id: number
  text: string
  source: string
  chunk_index: number
  score: number
  rrf_score: number
  method: string
}

export interface SearchResponse {
  query: string
  mode: SearchMode
  expand: boolean
  rerank: boolean
  count: number
  results: SearchHit[]
}

// ============ 结构 ============
export interface StructureItem {
  type: string
  id: string
  title: string
  has_proof: boolean
  has_formula: boolean
}

export interface StructureResponse {
  structure: Record<string, StructureItem[]>
}

// ============ 定理/章节 ============
export interface TheoremResult {
  title: string
  type: string
  id: string
  source: string
  has_proof: boolean
  has_formula: boolean
  content: string
}

export interface TheoremResponse {
  query: string
  count: number
  results: TheoremResult[]
}

export interface SectionResult {
  title: string
  type: string
  id: string
  source: string
  content: string
}

export interface SectionResponse {
  query: string
  count: number
  results: SectionResult[]
}

// ============ Chat ============
export interface ChatRequest {
  query: string
  top_k?: number
  mode?: SearchMode
  use_llm?: boolean
  expand?: boolean
  rerank?: boolean
}

export interface ChatResponse {
  answer: string
  evidence: string
  used_llm: boolean
  model?: string
  error?: string
}

// ============ Ingest ============
export interface IngestResult {
  ok: boolean
  source?: string
  chunks?: number
  total_chunks?: number
  structures?: number
  structure_types?: Record<string, number>
  elapsed_sec?: number
  error?: string
  formula_candidates?: number
}

export interface IngestionEvent {
  timestamp: string
  source: string
  event: 'started' | 'text_extracted' | 'structure_extracted' | 'chunked' | 'completed' | 'failed'
  stage?: string
  error?: string
  elapsed_sec?: number
  chunks?: number
  structures?: number
  quality?: {
    suspicious_glyphs: number
    math_dense_lines: number
    formula_extraction_risk: boolean
  }
}

export interface FormulaCandidate {
  id: string
  source: string
  page: number
  bbox: number[]
  raw_text: string
  latex_raw: string
  latex_verified: string
  review_status: string
  engine: string
  error: string
  image_path?: string
}

// ============ Chat 历史（前端 local 存储）============
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  evidence?: string
  used_llm?: boolean
  model?: string
  timestamp: number
  duration_ms?: number
}

export interface ChatSession {
  id: string
  title: string
  messages: ChatMessage[]
  createdAt: number
  updatedAt: number
}

// ============ V1 研究工作台 ============
export type ReviewStatus = 'candidate' | 'approved' | 'pending' | 'rejected'

export interface ResearchPaper {
  id: string
  title: string
  original_filename: string
  status: string
  page_count: number | null
  created_at: string
  updated_at: string
}

export interface ResearchFormula {
  id: string
  paper_id: string
  evidence_id: string
  latex_raw: string
  latex_verified: string | null
  recognition_engine: string
  confidence: number | null
  review_status: ReviewStatus
  version: number
  updated_at: string
}

export interface MathSymbol {
  id: string
  paper_id: string
  name: string
  kind: string
  shape: string[] | null
  domain: string | null
  constraints: string[] | null
  definition_formula_id: string | null
  scope: string
  review_status: ReviewStatus | 'needs_review'
  updated_at: string
}

export interface FormulaLogic {
  formula_id: string
  formula_role: string
  ast: Record<string, unknown>
  free_symbols: string[]
  defined_symbols: string[]
  dimension_signature: Record<string, string[]>
  constraints: string[]
  validation_status: 'valid' | 'warning' | 'failed' | 'not_supported'
  validation_messages: Array<{ level: string; code: string; message: string }>
  updated_at: string
}

export interface SymbolMapping {
  id: string
  source_symbol_id: string
  target_symbol_id: string
  source_paper_id: string
  target_paper_id: string
  mapping_type: string
  canonical_role: string
  evidence: Array<Record<string, unknown>>
  confidence: number
  review_status: ReviewStatus
  review_note: string | null
  updated_at: string
  source_symbol: MathSymbol | null
  target_symbol: MathSymbol | null
}
