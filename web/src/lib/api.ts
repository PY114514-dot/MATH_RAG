/**
 * 后端 API 客户端
 * - 所有 fetch 都走 /api 前缀（开发时被 vite proxy 到 8000）
 * - 失败抛 ApiError 供上层 catch
 */

import type {
  ChatRequest, ChatResponse, HealthStatus, IngestResult,
  SearchHit, SearchMode, SearchResponse, SectionResponse,
  Source, StructureResponse, TheoremResponse, RagStats, ResearchFormula, ResearchPaper, ReviewStatus, IngestionEvent, FormulaCandidate, FormulaLogic, MathSymbol, SymbolMapping,
} from '@/types/api'

const BASE = ''  // 同源

// ============ 错误处理 ============
export class ApiError extends Error {
  status: number
  body: any
  constructor(message: string, status: number, body: any) {
    super(message)
    this.status = status
    this.body = body
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(BASE + path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init.headers },
  })
  if (!r.ok) {
    let body: any
    try { body = await r.json() } catch { body = await r.text() }
    throw new ApiError(
      typeof body === 'object' ? (body.detail || body.error || r.statusText) : body,
      r.status,
      body,
    )
  }
  return r.json() as Promise<T>
}

async function uploadRequest<T>(path: string, form: FormData): Promise<T> {
  const response = await fetch(BASE + path, { method: 'POST', body: form })
  const contentType = response.headers.get('content-type') || ''
  const body = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : await response.text()
  if (!response.ok) {
    const message = typeof body === 'object' && body
      ? (body.detail || body.error || response.statusText)
      : (body || response.statusText)
    throw new ApiError(String(message), response.status, body)
  }
  if (typeof body !== 'object' || body === null) {
    throw new ApiError('服务器返回了非 JSON 成功响应。请检查后端日志。', response.status, body)
  }
  return body as T
}

// ============ 路由 ============
export const api = {
  // --- 健康 ---
  health: () => request<HealthStatus>('/api/health'),

  // --- Ingest ---
  ingest: async (file: File, forceOcr = false): Promise<IngestResult> => {
    const form = new FormData()
    form.append('file', file)
    form.append('force_ocr', String(forceOcr))
    return uploadRequest<IngestResult>('/api/ingest', form)
  },

  deleteSource: (name: string) =>
    request<{ ok: boolean; source: string; removed_chunks: number }>(
      `/api/source/${encodeURIComponent(name)}`,
      { method: 'DELETE' },
    ),

  // --- 检索 ---
  search: (params: {
    query: string
    top_k?: number
    mode?: SearchMode
    expand?: boolean
    rerank?: boolean
  }): Promise<SearchResponse> =>
    request<SearchResponse>('/api/search', {
      method: 'POST',
      body: JSON.stringify({ top_k: 5, mode: 'hybrid', expand: true, rerank: false, ...params }),
    }),

  // --- 结构 ---
  listSources: () => request<{ sources: Source[] }>('/api/sources'),
  listStructure: (source?: string) => {
    const q = source ? `?source=${encodeURIComponent(source)}` : ''
    return request<StructureResponse>('/api/structure' + q)
  },
  getStats: () => request<RagStats>('/api/stats'),
  getChunk: (id: number) => request<any>(`/api/chunk/${id}`),
  ingestionLogs: () => request<{ events: IngestionEvent[] }>('/api/logs/ingestion'),
  formulaCandidates: (source = '') => request<{ candidates: FormulaCandidate[] }>(`/api/formulas${source ? `?source=${encodeURIComponent(source)}` : ''}`),
  reviewFormulaCandidate: (id: string, latex_verified: string, status = 'approved') => request<{ candidate: FormulaCandidate }>(`/api/formulas/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify({ latex_verified, status }) }),

  // --- 定理/章节 ---
  findTheorem: (theorem_id: string, source = '') =>
    request<TheoremResponse>('/api/find/theorem', {
      method: 'POST',
      body: JSON.stringify({ theorem_id, source }),
    }),

  findSection: (section_id: string, source = '') =>
    request<SectionResponse>('/api/find/section', {
      method: 'POST',
      body: JSON.stringify({ section_id, source }),
    }),

  // --- Chat ---
  chat: (params: ChatRequest): Promise<ChatResponse> =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ top_k: 5, mode: 'hybrid', use_llm: true, expand: true, rerank: false, ...params }),
    }),

  // --- Rerank 控制 ---
  enableRerank: () => request<{ ok: boolean; status: any }>('/api/rerank/enable', { method: 'POST' }),
  disableRerank: () => request<{ ok: boolean; status: any }>('/api/rerank/disable', { method: 'POST' }),

  listResearchPapers: () => request<{ papers: ResearchPaper[] }>('/api/v1/papers'),
  uploadResearchPaper: async (file: File): Promise<{ paper: ResearchPaper; duplicate: boolean }> => {
    const form = new FormData()
    form.append('file', file)
    return uploadRequest<{ paper: ResearchPaper; duplicate: boolean }>('/api/v1/papers', form)
  },
  listResearchFormulas: (paperId: string) => request<{ formulas: ResearchFormula[] }>(`/api/v1/papers/${encodeURIComponent(paperId)}/formulas`),
  createFormulaCandidate: (paperId: string, payload: { page_no: number; latex_raw: string; recognition_engine?: string; confidence?: number | null }) => request<{ formula: ResearchFormula }>(`/api/v1/papers/${encodeURIComponent(paperId)}/formulas`, { method: 'POST', body: JSON.stringify(payload) }),
  reviewFormula: (formulaId: string, payload: { decision: Extract<ReviewStatus, 'approved' | 'pending' | 'rejected'>; latex_verified?: string; note?: string }) => request<{ formula: ResearchFormula }>(`/api/v1/formulas/${encodeURIComponent(formulaId)}/review`, { method: 'POST', body: JSON.stringify(payload) }),
  getFormulaLogic: (formulaId: string) => request<{ logic: FormulaLogic }>(`/api/v1/formulas/${encodeURIComponent(formulaId)}/logic`),
  rebuildFormulaLogic: (formulaId: string) => request<{ logic: FormulaLogic }>(`/api/v1/formulas/${encodeURIComponent(formulaId)}/logic/rebuild`, { method: 'POST' }),
  listMathSymbols: (paperId: string) => request<{ symbols: MathSymbol[] }>(`/api/v1/papers/${encodeURIComponent(paperId)}/symbols`),
  listSymbolMappings: (paperId: string) => request<{ mappings: SymbolMapping[] }>(`/api/v1/papers/${encodeURIComponent(paperId)}/symbol-mappings`),
  buildSymbolMappingCandidates: (paperId: string, targetPaperId: string) => request<{ mappings: SymbolMapping[] }>(`/api/v1/papers/${encodeURIComponent(paperId)}/symbol-mappings/candidates`, { method: 'POST', body: JSON.stringify({ target_paper_id: targetPaperId }) }),
  reviewSymbolMapping: (mappingId: string, payload: { decision: Extract<ReviewStatus, 'approved' | 'pending' | 'rejected'>; note?: string }) => request<{ mapping: SymbolMapping }>(`/api/v1/symbol-mappings/${encodeURIComponent(mappingId)}/review`, { method: 'POST', body: JSON.stringify(payload) }),
}

// 便捷类型导出
export type { SearchHit }
