import { useEffect, useRef, useState } from 'react'
import { Upload, Trash2, FileText, ChevronRight, ChevronDown, Loader2, Eye, X, Search, ScrollText, Check } from 'lucide-react'
import { api } from '@/lib/api'
import { useAppStore } from '@/store'
import { formatBytes, TYPE_ICONS } from '@/lib/utils'
import { Markdown } from '@/components/Markdown'
import { clsx } from 'clsx'
import type { FormulaCandidate, IngestionEvent, StructureItem, TheoremResult, SectionResult } from '@/types/api'

function stripLeadingTitle(content: string, title: string): string {
  const normalized = (value: string) => value.replace(/\s+/g, ' ').trim().toLowerCase()
  const expected = normalized(title)
  const lines = content.trimStart().split(/\r?\n/)
  let prefix = ''
  for (let index = 0; index < Math.min(3, lines.length); index += 1) {
    prefix = `${prefix} ${lines[index]}`.trim()
    const candidate = normalized(prefix)
    if (candidate === expected) return lines.slice(index + 1).join('\n').trimStart()
    if (!expected.startsWith(candidate)) break
  }
  return content
}

export function LibraryView() {
  const sources = useAppStore(s => s.sources)
  const refreshSources = useAppStore(s => s.refreshSources)
  const refreshHealth = useAppStore(s => s.refreshHealth)
  const setLoading = useAppStore(s => s.setLoading)
  const loading = useAppStore(s => s.loading)
  const showToast = useAppStore(s => s.showToast)
  const [dragOver, setDragOver] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [forceOcr, setForceOcr] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [selectedSource, setSelectedSource] = useState<string | null>(null)
  const [structure, setStructure] = useState<StructureItem[]>([])
  const [expandedTypes, setExpandedTypes] = useState<Set<string>>(new Set(['chapter', 'section']))
  const [findQuery, setFindQuery] = useState('')
  const [findResults, setFindResults] = useState<(TheoremResult | SectionResult)[]>([])
  const [findType, setFindType] = useState<'theorem' | 'section'>('theorem')
  const [preview, setPreview] = useState<TheoremResult | SectionResult | null>(null)
  const [ingestionEvents, setIngestionEvents] = useState<IngestionEvent[]>([])
  const [formulaCandidates, setFormulaCandidates] = useState<FormulaCandidate[]>([])

  const refreshIngestionLogs = async () => {
    try { setIngestionEvents((await api.ingestionLogs()).events.slice(0, 8)) } catch { /* Logs are supplementary. */ }
  }

  useEffect(() => {
    if (selectedSource) {
      api.listStructure(selectedSource).then(d => {
        setStructure(d.structure[selectedSource] || [])
      })
      api.formulaCandidates(selectedSource).then(d => setFormulaCandidates(d.candidates)).catch(() => setFormulaCandidates([]))
    } else {
      setStructure([])
      setFormulaCandidates([])
    }
  }, [selectedSource])
  useEffect(() => { void refreshIngestionLogs() }, [])

  const onUpload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      showToast('只支持 PDF', 'error')
      return
    }
    setUploading(true)
    setLoading('upload', true)
    showToast(`开始解析：${file.name}（可能需要数十秒）`, 'info')
    try {
      const r = await api.ingest(file, forceOcr)
      if (r.ok) {
        showToast(r.formula_candidates ? `✅ ${r.chunks} 块 · ${r.structures} 个结构 · ${r.formula_candidates} 条公式待复核` : `✅ ${r.chunks} 块 · ${r.structures} 个结构`, 'success')
        await refreshSources()
        await refreshHealth()
        setSelectedSource(file.name)
        await refreshIngestionLogs()
      } else {
        showToast('❌ ' + r.error, 'error')
      }
    } catch (e: any) {
      showToast('❌ ' + (e.message || e), 'error')
    } finally {
      void refreshIngestionLogs()
      setUploading(false)
      setLoading('upload', false)
    }
  }

  const onDelete = async (name: string) => {
    if (!confirm(`确定删除 "${name}" 的所有数据？此操作不可撤销。`)) return
    setLoading('delete_' + name, true)
    try {
      await api.deleteSource(name)
      showToast('已删除', 'success')
      if (selectedSource === name) setSelectedSource(null)
      await refreshSources()
      await refreshHealth()
    } catch (e: any) {
      showToast('❌ ' + e.message, 'error')
    } finally {
      setLoading('delete_' + name, false)
    }
  }

  const doFind = async () => {
    if (!findQuery.trim()) return
    try {
      if (findType === 'theorem') {
        const r = await api.findTheorem(findQuery.trim(), selectedSource || '')
        setFindResults(r.results)
        showToast(`找到 ${r.count} 条`, 'info')
      } else {
        const r = await api.findSection(findQuery.trim(), selectedSource || '')
        setFindResults(r.results)
        showToast(`找到 ${r.count} 条`, 'info')
      }
    } catch (e: any) {
      showToast('❌ ' + e.message, 'error')
    }
  }

  const onPreview = (s: StructureItem) => {
    if (s.type === 'chapter' || s.type === 'section') {
      api.findSection(s.id, selectedSource!).then(r => {
        if (r.results[0]) setPreview(r.results[0])
      })
    } else {
      // theorem / lemma / definition 等
      api.findTheorem(s.id, selectedSource!).then(r => {
        if (r.results[0]) setPreview(r.results[0])
      })
    }
  }

  const reviewFormulaCandidate = async (candidate: FormulaCandidate) => {
    const latex = prompt(`确认第 ${candidate.page} 页公式的 LaTeX：`, candidate.latex_verified || candidate.latex_raw)
    if (latex === null) return
    try {
      await api.reviewFormulaCandidate(candidate.id, latex)
      if (selectedSource) setFormulaCandidates((await api.formulaCandidates(selectedSource)).candidates)
      showToast('公式已确认并用于后续检索', 'success')
    } catch (error: any) { showToast('公式保存失败：' + (error.message || error), 'error') }
  }

  // 按类型分组
  const grouped = structure.reduce<Record<string, StructureItem[]>>((acc, s) => {
    (acc[s.type] = acc[s.type] || []).push(s)
    return acc
  }, {})

  // 排序
  const typeOrder = ['chapter', 'section', 'theorem', 'lemma', 'proposition', 'corollary', 'definition', 'remark', 'example', 'exercise', 'problem']
  const sortedTypes = Object.keys(grouped).sort((a, b) => {
    const ai = typeOrder.indexOf(a); const bi = typeOrder.indexOf(b)
    if (ai === -1 && bi === -1) return a.localeCompare(b)
    if (ai === -1) return 1
    if (bi === -1) return -1
    return ai - bi
  })

  return (
    <div className="flex-1 flex overflow-hidden">
      {/* 左：文档列表 + 上传区 */}
      <div className="w-72 border-r border-border-subtle flex flex-col bg-bg-panel/30">
        {/* 上传区 */}
        <div className="p-3 border-b border-border-subtle">
          <label
            className={clsx(
              'drop-zone block rounded-lg p-4 text-center cursor-pointer',
              dragOver && 'drag-over',
            )}
            onDragOver={e => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => {
              e.preventDefault()
              setDragOver(false)
              const f = e.dataTransfer.files[0]
              if (f) onUpload(f)
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={e => {
                const f = e.target.files?.[0]
                if (f) onUpload(f)
                e.target.value = ''
              }}
            />
            {uploading ? (
              <div className="flex items-center justify-center gap-2 text-text-dim">
                <Loader2 size={16} className="animate-spin" />
                <span className="text-sm">解析中...</span>
              </div>
            ) : (
              <>
                <Upload size={20} className="mx-auto mb-2 text-text-dim" />
                <div className="text-sm text-text">点击或拖拽 PDF</div>
                <div className="text-xs text-text-faint mt-1">支持文字 / 扫描版（自动 OCR）</div>
              </>
            )}
          </label>
          <label className="flex items-center gap-2 mt-2 text-xs text-text-dim cursor-pointer">
            <input
              type="checkbox"
              checked={forceOcr}
              onChange={e => setForceOcr(e.target.checked)}
            />
            强制 OCR（扫描版）
          </label>
        </div>

        {/* 文档列表 */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {sources.length === 0 && (
            <div className="text-center text-text-faint py-8 text-xs">
              暂无文档。上传第一个 PDF 开始。
            </div>
          )}
          {sources.map(s => (
            <div
              key={s.name}
              onClick={() => setSelectedSource(s.name)}
              className={clsx(
                'group p-2 rounded cursor-pointer text-sm',
                selectedSource === s.name
                  ? 'bg-accent/10 border border-accent/30'
                  : 'hover:bg-bg-subtle border border-transparent',
              )}
            >
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 truncate flex-1">
                  <FileText size={12} className="text-text-dim flex-shrink-0" />
                  <span className="truncate">{s.name}</span>
                </span>
                <button
                  onClick={e => { e.stopPropagation(); onDelete(s.name) }}
                  disabled={loading['delete_' + s.name]}
                  className="opacity-0 group-hover:opacity-100 text-text-faint hover:text-accent-red p-1"
                >
                  {loading['delete_' + s.name] ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
                </button>
              </div>
              <div className="text-xs text-text-faint mt-0.5 ml-5">{s.chunks} 块</div>
            </div>
          ))}
        </div>
        <div className="border-t border-border-subtle p-3 max-h-44 overflow-y-auto">
          <div className="flex items-center gap-1.5 text-xs font-medium text-text-dim mb-2"><ScrollText size={13} /> 导入日志</div>
          {ingestionEvents.length === 0 && <div className="text-xs text-text-faint">暂无导入记录</div>}
          <div className="space-y-1.5">
            {ingestionEvents.map((event, index) => <div key={`${event.timestamp}-${index}`} className="text-[11px] text-text-faint leading-relaxed">
              <span className={event.event === 'failed' ? 'text-accent-red' : event.quality?.formula_extraction_risk ? 'text-accent-amber' : 'text-accent-teal'}>{event.event === 'failed' ? '失败' : event.event === 'completed' ? '完成' : event.event === 'chunked' ? '分块' : '解析'}</span>
              <span> · {event.source}</span>
              {event.chunks !== undefined && <span> · {event.chunks} 块</span>}
              {event.quality?.formula_extraction_risk && <span> · 公式提取需复核</span>}
              {event.error && <div className="text-accent-red break-words">{event.error}</div>}
            </div>)}
          </div>
        </div>
      </div>

      {/* 中：结构浏览 */}
      <div className={clsx(
        'flex flex-col overflow-hidden border-r border-border-subtle',
        preview ? 'w-1/3' : 'flex-1',
      )}>
        {selectedSource ? (
          <>
            <div className="p-3 border-b border-border-subtle flex items-center gap-2">
              <span className="text-sm text-text">{selectedSource}</span>
              <span className="text-xs text-text-faint">· {structure.length} 个结构</span>
              {formulaCandidates.length > 0 && <span className="text-xs text-accent-amber">· {formulaCandidates.length} 条公式待复核</span>}
            </div>
            <div className="flex-1 overflow-y-auto p-2">
              {formulaCandidates.length > 0 && (
                <details open className="mb-4 rounded-lg border border-accent-amber/30 bg-[#E6DCCD]/25 p-3">
                  <summary className="cursor-pointer text-sm font-medium text-text">需要二次复核的公式（{formulaCandidates.length}）</summary>
                  <p className="mt-1 text-xs text-text-dim">确认后会以 LaTeX 形式显示在定理和章节预览中，并参与公式检索。</p>
                  <div className="mt-3 space-y-3">
                    {formulaCandidates.map(candidate => <div key={candidate.id} className="rounded border border-border-subtle bg-bg-panel p-2 text-xs">
                      <div className="flex items-center justify-between gap-2 text-text-faint"><span>第 {candidate.page} 页 · {candidate.engine}</span><button onClick={() => void reviewFormulaCandidate(candidate)} className="text-accent-teal hover:text-accent flex items-center gap-1"><Check size={12} /> 确认/编辑 LaTeX</button></div>
                      <img className="mt-2 max-h-28 max-w-full rounded border border-border-subtle bg-white" src={`/api/formula-image?candidate_id=${encodeURIComponent(candidate.id)}`} alt={`第 ${candidate.page} 页公式候选`} />
                      <div className="mt-2 break-words font-mono text-text-dim">{candidate.latex_verified || candidate.latex_raw || '尚未识别为 LaTeX'}</div>
                      {candidate.error && <div className="mt-1 text-accent-red">{candidate.error}</div>}
                    </div>)}
                  </div>
                </details>
              )}
              {sortedTypes.map(type => {
                const items = grouped[type]
                if (!items || !items.length) return null
                const isExpanded = expandedTypes.has(type)
                return (
                  <div key={type} className="mb-1">
                    <button
                      onClick={() => {
                        const ns = new Set(expandedTypes)
                        ns.has(type) ? ns.delete(type) : ns.add(type)
                        setExpandedTypes(ns)
                      }}
                      className="w-full flex items-center gap-1 px-2 py-1 text-xs text-text-dim hover:text-text uppercase tracking-wider"
                    >
                      {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                      <span>{TYPE_ICONS[type] || '•'}</span>
                      <span>{type}</span>
                      <span className="text-text-faint">({items.length})</span>
                    </button>
                    {isExpanded && (
                      <div className="ml-3 space-y-0.5">
                        {items.map((s, i) => (
                          <div
                            key={i}
                            onClick={() => onPreview(s)}
                            className="group flex items-center gap-1.5 px-2 py-1 rounded text-sm text-text-dim
                                       hover:bg-bg-subtle hover:text-text cursor-pointer"
                          >
                            <span className="truncate flex-1">{s.title}</span>
                            {s.has_proof && <span className="text-[10px] text-accent-teal">证</span>}
                            {s.has_formula && <span className="text-[10px] text-accent-amber">∑</span>}
                            <Eye size={11} className="opacity-0 group-hover:opacity-100 text-text-faint" />
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
              {structure.length === 0 && (
                <div className="text-center text-text-faint py-8 text-sm">无结构数据</div>
              )}
            </div>
          </>
        ) : (
          /* 精确查找面板 */
          <div className="flex-1 flex flex-col p-4">
            <h2 className="text-sm font-semibold text-text mb-3">精确查找</h2>
            <div className="flex gap-2 mb-3">
              <button
                onClick={() => setFindType('theorem')}
                className={clsx(
                  'px-3 py-1 rounded text-sm',
                  findType === 'theorem' ? 'bg-accent text-white' : 'bg-bg-subtle text-text-dim',
                )}
              >
                定理 / 引理
              </button>
              <button
                onClick={() => setFindType('section')}
                className={clsx(
                  'px-3 py-1 rounded text-sm',
                  findType === 'section' ? 'bg-accent text-white' : 'bg-bg-subtle text-text-dim',
                )}
              >
                章节
              </button>
            </div>
            <div className="flex gap-2 mb-4">
              <input
                value={findQuery}
                onChange={e => setFindQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && doFind()}
                placeholder={findType === 'theorem' ? '如 "2.1.3" / "Theorem 2.1"' : '如 "Chapter 1" / "第一章"'}
                className="flex-1 px-3 py-2 bg-bg-subtle border border-border rounded text-sm focus:outline-none focus:border-accent"
              />
              <button
                onClick={doFind}
                className="px-4 bg-accent text-white rounded text-sm"
              >
                <Search size={14} />
              </button>
            </div>
            <div className="space-y-2 overflow-y-auto">
              {findResults.map((r, i) => (
                <div
                  key={i}
                  onClick={() => setPreview(r)}
                  className="p-3 bg-bg-subtle border border-border-subtle rounded cursor-pointer hover:border-accent"
                >
                  <div className="text-sm text-accent-teal">{r.title}</div>
                  <div className="text-xs text-text-faint mt-1">{r.source}</div>
                </div>
              ))}
            </div>
            {findResults.length === 0 && findQuery && (
              <div className="text-center text-text-faint text-sm py-8">未找到</div>
            )}
          </div>
        )}
      </div>

      {/* 右：内容预览 */}
      {preview && (
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="h-10 border-b border-border-subtle flex items-center px-3 gap-2 bg-bg-panel/30">
            <span className="text-sm text-text-dim">{preview.source}</span>
            <div className="flex-1" />
            <button onClick={() => setPreview(null)} className="text-text-faint hover:text-text p-1">
              <X size={14} />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-6">
            <h2 className="text-lg font-semibold text-text mb-3">{preview.title}</h2>
            {('has_proof' in preview) && (preview as TheoremResult).has_proof && (
              <span className="text-xs text-accent-teal mr-2">含证明</span>
            )}
            {('has_formula' in preview) && (preview as TheoremResult).has_formula && (
              <span className="text-xs text-accent-amber">含公式</span>
            )}
            <div className="mt-4">
              <Markdown content={stripLeadingTitle(preview.content, preview.title)} className="text-text leading-relaxed" />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
