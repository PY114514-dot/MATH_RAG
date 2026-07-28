import { useState } from 'react'
import { Search, Sliders, FileText, Loader2 } from 'lucide-react'
import { api } from '@/lib/api'
import { useAppStore, useSettings } from '@/store'
import type { SearchHit, SearchMode } from '@/types/api'
import { highlightQuery, TYPE_ICONS, formatTime } from '@/lib/utils'
import { Markdown } from '@/components/Markdown'
import { clsx } from 'clsx'

export function SearchView() {
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<SearchHit[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedHit, setSelectedHit] = useState<SearchHit | null>(null)
  const [searchedAt, setSearchedAt] = useState<number | null>(null)
  const [searchMeta, setSearchMeta] = useState<{ expand: boolean; rerank: boolean; mode: string } | null>(null)

  const mode = useSettings(s => s.searchMode)
  const setMode = (m: SearchMode) => useSettings.getState().set('searchMode', m)
  const topK = useSettings(s => s.topK)
  const setTopK = (n: number) => useSettings.getState().set('topK', n)
  const expand = useSettings(s => s.expandQuery)
  const setExpand = (v: boolean) => useSettings.getState().set('expandQuery', v)
  const rerank = useSettings(s => s.rerank)
  const setRerank = (v: boolean) => useSettings.getState().set('rerank', v)
  const showToast = useAppStore(s => s.showToast)

  const doSearch = async () => {
    if (!query.trim() || busy) return
    setBusy(true)
    setError(null)
    setSelectedHit(null)
    try {
      const data = await api.search({
        query: query.trim(),
        mode,
        top_k: topK,
        expand,
        rerank,
      })
      setHits(data.results)
      setSearchedAt(Date.now())
      setSearchMeta({ expand: data.expand, rerank: data.rerank, mode: data.mode })
      if (data.count === 0) {
        showToast('未找到相关内容', 'info')
      }
    } catch (e: any) {
      setError(e.message || String(e))
      showToast('搜索失败：' + (e.message || e), 'error')
    } finally {
      setBusy(false)
    }
  }

  const maxScore = hits.length > 0
    ? Math.max(...hits.map(h => Math.abs(h.rrf_score || h.score)))
    : 1

  return (
    <div className="flex-1 flex overflow-hidden">
      {/* 左：结果列表 */}
      <div className={clsx(
        'flex flex-col overflow-hidden border-r border-border-subtle',
        selectedHit ? 'w-1/2' : 'w-full',
      )}>
        {/* 搜索栏 */}
        <div className="p-3 border-b border-border-subtle space-y-2">
          <div className="flex gap-2">
            <div className="flex-1 relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-text-faint" />
              <input
                value={query}
                onChange={e => setQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && doSearch()}
                placeholder="搜索：词 / 句子 / 公式 / 定理号"
                className="w-full pl-9 pr-3 py-2 bg-bg-subtle border border-border rounded
                           text-sm focus:outline-none focus:border-accent"
              />
            </div>
            <button
              onClick={doSearch}
              disabled={busy || !query.trim()}
              className="px-4 bg-accent text-white rounded text-sm hover:bg-accent/90
                         disabled:opacity-40 flex items-center gap-1.5"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
              检索
            </button>
          </div>

          {/* 高级选项 */}
          <details className="text-xs text-text-dim">
            <summary className="cursor-pointer hover:text-text flex items-center gap-1 select-none">
              <Sliders size={12} /> 高级选项
            </summary>
            <div className="mt-2 p-2 bg-bg-subtle rounded space-y-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-text-faint">模式：</span>
                {(['hybrid', 'vector', 'bm25'] as SearchMode[]).map(m => (
                  <button
                    key={m}
                    onClick={() => setMode(m)}
                    className={clsx(
                      'px-2 py-0.5 rounded text-xs',
                      mode === m ? 'bg-accent text-white' : 'bg-bg hover:bg-bg-hover text-text-dim',
                    )}
                  >
                    {m === 'hybrid' ? '混合' : m === 'vector' ? '向量' : 'BM25'}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <span className="text-text-faint">Top-K：</span>
                <input
                  type="number" min={1} max={20}
                  value={topK}
                  onChange={e => setTopK(Math.max(1, Math.min(20, +e.target.value)))}
                  className="w-16 px-2 py-0.5 bg-bg border border-border rounded text-xs"
                />
                <label className="flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={expand} onChange={e => setExpand(e.target.checked)} />
                  同义词扩展
                </label>
                <label className="flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={rerank} onChange={e => setRerank(e.target.checked)} />
                  Cross-encoder 重排
                </label>
              </div>
            </div>
          </details>
        </div>

        {/* 结果列表 */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {error && (
            <div className="p-3 bg-accent-red/10 border border-accent-red/30 rounded text-sm text-accent-red">
              ❌ {error}
            </div>
          )}
          {!busy && hits.length === 0 && !error && (
            <div className="text-center text-text-faint py-12 text-sm">
              {searchedAt ? '未找到相关结果。试试调整查询词或切换模式。' : '输入查询以开始检索'}
            </div>
          )}
          {hits.map((h, i) => {
            const score = h.rrf_score || h.score
            const pct = Math.min(100, (Math.abs(score) / maxScore) * 100)
            return (
              <div
                key={h.id}
                onClick={() => setSelectedHit(h)}
                className={clsx(
                  'p-3 rounded border cursor-pointer transition-colors',
                  selectedHit?.id === h.id
                    ? 'border-accent bg-accent/5'
                    : 'border-border-subtle bg-bg-subtle hover:border-accent/50',
                )}
              >
                <div className="flex items-center justify-between text-xs text-text-dim mb-1.5">
                  <span className="flex items-center gap-2">
                    <span className="text-text-faint">#{i + 1}</span>
                    <FileText size={11} />
                    <span className="text-text-dim">{h.source}</span>
                    <span className="text-text-faint">· 块 #{h.chunk_index}</span>
                    <span className="text-accent-teal text-[10px]">[{h.method}]</span>
                  </span>
                  <span className="font-mono">{score.toFixed(4)}</span>
                </div>
                <div className="h-1 bg-bg rounded overflow-hidden">
                  <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
                </div>
                <div
                  className="text-sm mt-2 text-text-dim leading-relaxed line-clamp-3"
                  dangerouslySetInnerHTML={{
                    __html: highlightQuery(escapeHtml(h.text), query)
                  }}
                />
              </div>
            )
          })}
        </div>

        {hits.length > 0 && searchMeta && (
          <div className="border-t border-border-subtle p-2 text-xs text-text-faint flex items-center gap-2">
            <span>共 {hits.length} 条结果</span>
            <span>·</span>
            <span>模式: {searchMeta.mode}</span>
            {searchMeta.expand && <><span>·</span><span className="text-accent-teal">同义词扩展</span></>}
            {searchMeta.rerank && <><span>·</span><span className="text-accent-amber">重排</span></>}
            <div className="flex-1" />
            <span>{searchedAt && formatTime(searchedAt)}</span>
          </div>
        )}
      </div>

      {/* 右：详情面板 */}
      {selectedHit && (
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="h-10 border-b border-border-subtle flex items-center px-3 gap-2 bg-bg-panel/30">
            <span className="text-sm text-text-dim">📄 {selectedHit.source} · 块 #{selectedHit.chunk_index}</span>
            <div className="flex-1" />
            <button
              onClick={() => setSelectedHit(null)}
              className="text-xs text-text-faint hover:text-text px-2 py-1"
            >
              关闭
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-6">
            <Markdown
              content={selectedHit.text}
              className="text-text leading-relaxed"
            />
            <div className="mt-6 pt-4 border-t border-border-subtle text-xs text-text-faint">
              <div>方法: <span className="text-text-dim">{selectedHit.method}</span></div>
              <div>Score: <span className="font-mono">{selectedHit.score.toFixed(4)}</span></div>
              <div>RRF Score: <span className="font-mono">{selectedHit.rrf_score.toFixed(6)}</span></div>
              <div>Chunk ID: <span className="font-mono">#{selectedHit.id}</span></div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}
