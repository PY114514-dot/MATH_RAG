import { useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, FileText, GitCompareArrows, Loader2, Plus, RefreshCw, Upload, X } from 'lucide-react'
import { api } from '@/lib/api'
import type { ResearchFormula, ResearchPaper, ReviewStatus, SymbolMapping } from '@/types/api'
import { clsx } from 'clsx'
import { useAppStore } from '@/store'

const statusLabel: Record<ReviewStatus, string> = {
  candidate: '候选', approved: '已确认', pending: '待定', rejected: '已拒绝',
}

export function ReviewView() {
  const showToast = useAppStore(state => state.showToast)
  const [papers, setPapers] = useState<ResearchPaper[]>([])
  const [selectedPaper, setSelectedPaper] = useState<ResearchPaper | null>(null)
  const [formulas, setFormulas] = useState<ResearchFormula[]>([])
  const [mappings, setMappings] = useState<SymbolMapping[]>([])
  const [comparisonPaperId, setComparisonPaperId] = useState('')
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [adding, setAdding] = useState(false)
  const [pageNo, setPageNo] = useState(1)
  const [latex, setLatex] = useState('')
  const [reviewing, setReviewing] = useState<string | null>(null)
  const [mappingBusy, setMappingBusy] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const loadPapers = async () => {
    setLoading(true)
    try {
      const response = await api.listResearchPapers()
      setPapers(response.papers)
      setSelectedPaper(current => current && response.papers.find(item => item.id === current.id) || response.papers[0] || null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void loadPapers() }, [])
  useEffect(() => {
    if (!selectedPaper) { setFormulas([]); setMappings([]); return }
    void Promise.all([api.listResearchFormulas(selectedPaper.id), api.listSymbolMappings(selectedPaper.id)])
      .then(([formulaResult, mappingResult]) => { setFormulas(formulaResult.formulas); setMappings(mappingResult.mappings) })
      .catch(() => { setFormulas([]); setMappings([]) })
  }, [selectedPaper])

  useEffect(() => {
    if (comparisonPaperId === selectedPaper?.id) setComparisonPaperId('')
  }, [comparisonPaperId, selectedPaper])

  const upload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith('.pdf')) return
    setUploading(true)
    try {
      const result = await api.uploadResearchPaper(file)
      await loadPapers()
      setSelectedPaper(result.paper)
      showToast(result.duplicate ? '该 PDF 已在审核工作台中。' : 'PDF 已登记，等待解析与审核。', 'success')
    } catch (error: any) {
      showToast(`PDF 导入失败：${error.message || error}`, 'error')
    } finally { setUploading(false) }
  }

  const addFormula = async () => {
    if (!selectedPaper || !latex.trim()) return
    setAdding(true)
    try {
      await api.createFormulaCandidate(selectedPaper.id, { page_no: pageNo, latex_raw: latex.trim(), recognition_engine: 'manual' })
      setLatex('')
      setFormulas((await api.listResearchFormulas(selectedPaper.id)).formulas)
    } finally { setAdding(false) }
  }

  const review = async (formula: ResearchFormula, decision: 'approved' | 'pending' | 'rejected') => {
    setReviewing(formula.id)
    try {
      const result = await api.reviewFormula(formula.id, { decision, latex_verified: decision === 'approved' ? (formula.latex_verified || formula.latex_raw) : undefined })
      setFormulas(items => items.map(item => item.id === formula.id ? result.formula : item))
    } finally { setReviewing(null) }
  }

  const buildMappings = async () => {
    if (!selectedPaper || !comparisonPaperId) return
    setMappingBusy('build')
    try {
      const result = await api.buildSymbolMappingCandidates(selectedPaper.id, comparisonPaperId)
      setMappings(await api.listSymbolMappings(selectedPaper.id).then(value => value.mappings))
      showToast(result.mappings.length ? `生成 ${result.mappings.length} 条角色映射候选。` : '没有找到可解释的角色映射候选。', 'success')
    } catch (error: any) {
      showToast(`生成映射失败：${error.message || error}`, 'error')
    } finally { setMappingBusy(null) }
  }

  const reviewMapping = async (mapping: SymbolMapping, decision: 'approved' | 'pending' | 'rejected') => {
    setMappingBusy(mapping.id)
    try {
      const result = await api.reviewSymbolMapping(mapping.id, { decision })
      setMappings(items => items.map(item => item.id === mapping.id ? result.mapping : item))
    } catch (error: any) {
      showToast(`更新映射失败：${error.message || error}`, 'error')
    } finally { setMappingBusy(null) }
  }

  const otherPapers = papers.filter(paper => paper.id !== selectedPaper?.id)

  return <div className="flex-1 flex overflow-hidden">
    <aside className="w-80 border-r border-border-subtle bg-bg-panel/30 flex flex-col">
      <div className="p-3 border-b border-border-subtle">
        <input ref={inputRef} type="file" accept=".pdf" className="hidden" onChange={event => { const file = event.target.files?.[0]; if (file) void upload(file); event.target.value = '' }} />
        <button onClick={() => inputRef.current?.click()} disabled={uploading} className="w-full rounded border border-dashed border-accent/50 px-3 py-3 text-sm text-accent hover:bg-accent/10 flex items-center justify-center gap-2">
          {uploading ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />} 导入待审核 PDF
        </button>
        <p className="mt-2 text-xs text-text-faint">先登记原始文件；公式解析结果将以候选方式进入审核。</p>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {loading && <div className="p-4 text-sm text-text-faint">正在加载…</div>}
        {!loading && papers.length === 0 && <div className="p-4 text-sm text-text-faint">还没有研究工作台论文。</div>}
        {papers.map(paper => <button key={paper.id} onClick={() => setSelectedPaper(paper)} className={clsx('w-full text-left rounded p-2.5 border', selectedPaper?.id === paper.id ? 'border-accent bg-accent/10' : 'border-transparent hover:bg-bg-subtle')}>
          <div className="flex gap-2"><FileText size={15} className="mt-0.5 text-text-dim shrink-0" /><span className="text-sm text-text line-clamp-2">{paper.title}</span></div>
          <div className="mt-1 pl-6 text-xs text-text-faint">{paper.page_count ? `${paper.page_count} 页` : '页数待解析'} · {paper.status}</div>
        </button>)}
      </div>
    </aside>
    <section className="flex-1 min-w-0 overflow-y-auto p-6">
      {!selectedPaper ? <EmptyState /> : <>
        <div className="flex items-start justify-between gap-4 mb-6"><div><p className="text-xs uppercase tracking-wider text-text-faint">论文审核工作台</p><h1 className="mt-1 text-xl font-semibold text-text">{selectedPaper.title}</h1><p className="mt-1 text-sm text-text-dim">原始文件：{selectedPaper.original_filename} · 状态：{selectedPaper.status}</p></div><div className="rounded bg-bg-subtle px-3 py-2 text-xs text-text-dim">{formulas.length} 个公式候选</div></div>
        <div className="rounded-lg border border-border-subtle bg-bg-panel p-4 mb-5">
          <div className="flex items-center gap-2 text-sm font-medium text-text"><Plus size={15} /> 手工录入公式候选</div>
          <p className="mt-1 text-xs text-text-faint">第一轮质量验证可先录入关键目标函数或更新规则，再确认其标准 LaTeX。</p>
          <div className="mt-3 flex gap-2"><input type="number" min={1} value={pageNo} onChange={event => setPageNo(Math.max(1, Number(event.target.value)))} className="w-20 rounded border border-border bg-bg px-2 py-2 text-sm" title="页码" /><input value={latex} onChange={event => setLatex(event.target.value)} placeholder="LaTeX，例如 W \gets W \odot ..." className="flex-1 rounded border border-border bg-bg px-3 py-2 font-mono text-sm" /><button onClick={() => void addFormula()} disabled={!latex.trim() || adding} className="rounded bg-accent px-3 py-2 text-sm text-white disabled:opacity-50">{adding ? '保存中…' : '加入候选'}</button></div>
        </div>
        <div className="space-y-3">{formulas.length === 0 && <div className="rounded border border-border-subtle p-8 text-center text-sm text-text-faint">尚无公式候选。PDF 自动解析接入后会在这里产生待审核条目。</div>}{formulas.map(formula => <FormulaCard key={formula.id} formula={formula} busy={reviewing === formula.id} onReview={review} />)}</div>
        <section className="mt-8 rounded-lg border border-border-subtle bg-bg-panel p-4">
          <div className="flex items-center gap-2 text-sm font-medium text-text"><GitCompareArrows size={16} /> 跨论文变量角色对齐</div>
          <p className="mt-1 text-xs text-text-faint">变量默认按论文隔离；系统只依据已确认公式生成候选，不会按名称自动合并。</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <select value={comparisonPaperId} onChange={event => setComparisonPaperId(event.target.value)} className="min-w-56 rounded border border-border bg-bg px-3 py-2 text-sm">
              <option value="">选择一篇对照论文…</option>
              {otherPapers.map(paper => <option key={paper.id} value={paper.id}>{paper.title}</option>)}
            </select>
            <button onClick={() => void buildMappings()} disabled={!comparisonPaperId || mappingBusy !== null} className="rounded bg-accent px-3 py-2 text-sm text-white disabled:opacity-50 flex items-center gap-1">
              {mappingBusy === 'build' ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />} 生成候选
            </button>
          </div>
          <div className="mt-4 space-y-2">
            {mappings.length === 0 && <p className="text-xs text-text-faint">尚无映射候选。请先确认两篇论文中的公式与变量维度。</p>}
            {mappings.map(mapping => <MappingCard key={mapping.id} mapping={mapping} busy={mappingBusy === mapping.id} papers={papers} onReview={reviewMapping} />)}
          </div>
        </section>
      </>}
    </section>
  </div>
}

function FormulaCard({ formula, busy, onReview }: { formula: ResearchFormula; busy: boolean; onReview: (formula: ResearchFormula, decision: 'approved' | 'pending' | 'rejected') => Promise<void> }) {
  const statusClass: Record<ReviewStatus, string> = { candidate: 'text-accent-amber', approved: 'text-accent-teal', pending: 'text-text-dim', rejected: 'text-accent-red' }
  return <article className="rounded-lg border border-border-subtle bg-bg-panel p-4"><div className="flex justify-between gap-3"><div className="text-xs text-text-faint">候选公式 · 版本 {formula.version} · {formula.recognition_engine}</div><span className={clsx('text-xs', statusClass[formula.review_status])}>{statusLabel[formula.review_status]}</span></div><pre className="mt-3 whitespace-pre-wrap rounded bg-bg p-3 overflow-x-auto text-sm text-text font-mono">{formula.latex_verified || formula.latex_raw}</pre><div className="mt-3 flex items-center gap-2"><button onClick={() => void onReview(formula, 'approved')} disabled={busy} className="rounded px-2 py-1 text-xs text-accent-teal hover:bg-accent-teal/10 flex items-center gap-1"><Check size={13} /> 确认</button><button onClick={() => void onReview(formula, 'pending')} disabled={busy} className="rounded px-2 py-1 text-xs text-text-dim hover:bg-bg-subtle flex items-center gap-1"><ChevronRight size={13} /> 待定</button><button onClick={() => void onReview(formula, 'rejected')} disabled={busy} className="rounded px-2 py-1 text-xs text-accent-red hover:bg-accent-red/10 flex items-center gap-1"><X size={13} /> 拒绝</button></div></article>
}

function MappingCard({ mapping, busy, papers, onReview }: { mapping: SymbolMapping; busy: boolean; papers: ResearchPaper[]; onReview: (mapping: SymbolMapping, decision: 'approved' | 'pending' | 'rejected') => Promise<void> }) {
  const statusClass: Record<ReviewStatus, string> = { candidate: 'text-accent-amber', approved: 'text-accent-teal', pending: 'text-text-dim', rejected: 'text-accent-red' }
  const sourcePaper = papers.find(paper => paper.id === mapping.source_paper_id)?.title || '源论文'
  const targetPaper = papers.find(paper => paper.id === mapping.target_paper_id)?.title || '对照论文'
  const sourceName = mapping.source_symbol?.name || '未知符号'
  const targetName = mapping.target_symbol?.name || '未知符号'
  const sourceShape = mapping.source_symbol?.shape?.join(' × ')
  const targetShape = mapping.target_symbol?.shape?.join(' × ')
  return <article className="rounded border border-border-subtle bg-bg p-3 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2"><div className="font-mono text-text">{sourceName} <span className="text-text-faint">→</span> {targetName}</div><span className={clsx('text-xs', statusClass[mapping.review_status])}>{statusLabel[mapping.review_status]}</span></div>
    <div className="mt-1 text-xs text-text-dim">角色：{mapping.canonical_role} · 置信度：{Math.round(mapping.confidence * 100)}%</div>
    <div className="mt-1 text-xs text-text-faint">{sourcePaper}{sourceShape ? ` (${sourceShape})` : ''} ↔ {targetPaper}{targetShape ? ` (${targetShape})` : ''}</div>
    <p className="mt-2 text-xs text-text-faint">依据：角色、变量类型、张量阶与取值域；变量名称不参与判定。</p>
    {mapping.review_status === 'candidate' && <div className="mt-2 flex items-center gap-2"><button onClick={() => void onReview(mapping, 'approved')} disabled={busy} className="rounded px-2 py-1 text-xs text-accent-teal hover:bg-accent-teal/10"><Check size={13} className="inline mr-1" />确认</button><button onClick={() => void onReview(mapping, 'pending')} disabled={busy} className="rounded px-2 py-1 text-xs text-text-dim hover:bg-bg-subtle">待定</button><button onClick={() => void onReview(mapping, 'rejected')} disabled={busy} className="rounded px-2 py-1 text-xs text-accent-red hover:bg-accent-red/10"><X size={13} className="inline mr-1" />拒绝</button></div>}
  </article>
}

function EmptyState() { return <section className="flex-1 flex items-center justify-center text-center"><div><FileText size={28} className="mx-auto text-text-faint" /><h1 className="mt-3 text-lg font-medium text-text">从一篇 NMF 论文开始</h1><p className="mt-2 text-sm text-text-faint">导入后，论文、公式候选与人工审核记录将留在本地研究工作台。</p></div></section> }
