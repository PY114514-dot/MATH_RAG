import { useState } from 'react'
import { RefreshCw, Eye, EyeOff, Sparkles, Check, X } from 'lucide-react'
import { api } from '@/lib/api'
import { useAppStore, useSettings } from '@/store'
import { clsx } from 'clsx'

export function SettingsView() {
  const health = useAppStore(s => s.health)
  const refreshHealth = useAppStore(s => s.refreshHealth)
  const showToast = useAppStore(s => s.showToast)

  const useLlm = useSettings(s => s.useLlm)
  const setUseLlm = (v: boolean) => useSettings.getState().set('useLlm', v)
  const expand = useSettings(s => s.expandQuery)
  const setExpand = (v: boolean) => useSettings.getState().set('expandQuery', v)
  const rerank = useSettings(s => s.rerank)
  const setRerank = (v: boolean) => useSettings.getState().set('rerank', v)

  const [rerankBusy, setRerankBusy] = useState(false)

  const toggleRerank = async () => {
    setRerankBusy(true)
    try {
      if (rerank) {
        await api.disableRerank()
        setRerank(false)
        showToast('Rerank 已禁用', 'info')
      } else {
        const r = await api.enableRerank()
        if (r.ok) {
          setRerank(true)
          showToast('Rerank 已启用', 'success')
        } else {
          showToast('启用失败：' + (r.status?.load_error || '未知'), 'error')
        }
      }
      await refreshHealth()
    } catch (e: any) {
      showToast('❌ ' + e.message, 'error')
    } finally {
      setRerankBusy(false)
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 max-w-3xl mx-auto w-full">
      <h1 className="text-2xl font-bold text-text mb-1">设置</h1>
      <p className="text-sm text-text-dim mb-6">配置 MATH_RAG 检索 / 聊天行为</p>

      {/* 状态总览 */}
      <Section title="系统状态">
        <Row label="后端" value={health ? '✓ 已连接' : '未连接'} ok={!!health} />
        <Row label="DeepSeek API" value={health?.deepseek?.status === 'ok' ? '✓ 已配置' : '✗ 未配置 / 不可达'} ok={health?.deepseek?.status === 'ok'} />
        <Row label="知识库" value={
          health?.stats
            ? `${health.stats.documents} 文档 · ${health.stats.chunks} 块 · ${health.stats.structures} 结构`
            : '未知'
        } />
        <Row label="Rerank 模型" value={
          health?.rerank?.loaded
            ? `✓ ${health.rerank.model}`
            : health?.rerank?.enabled
            ? '加载中...'
            : '未启用'
        } ok={!!health?.rerank?.loaded} />
        {health?.rerank?.load_error && (
          <div className="mt-2 p-2 bg-accent-red/10 border border-accent-red/30 rounded text-xs text-accent-red">
            {health.rerank.load_error}
          </div>
        )}
      </Section>

      {/* 检索设置 */}
      <Section title="检索行为">
        <Toggle label="使用 LLM 润色（DeepSeek）" desc="关闭后聊天只返回原始检索结果，不调用 LLM" value={useLlm} onChange={setUseLlm} />
        <Toggle label="同义词扩展（中英术语）" desc="查询时自动扩展同义词变体，跨语言命中更多文档" value={expand} onChange={setExpand} />
        <Toggle label="Cross-encoder 重排序" desc="在初检后用 bge-reranker 二次精排。需要安装 sentence-transformers 并手动启用。" value={rerank} onChange={toggleRerank} disabled={rerankBusy} />
      </Section>

      {/* 数据管理 */}
      <Section title="数据管理">
        <div className="text-sm text-text-dim space-y-1">
          <div>• 知识库存储在 <code className="text-accent-teal">backend/data/</code></div>
          <div>• 向量库在 <code className="text-accent-teal">backend/data/qdrant_db/</code></div>
          <div>• 全文和结构在 <code className="text-accent-teal">backend/data/*.json</code></div>
        </div>
        <button
          onClick={refreshHealth}
          className="mt-3 px-3 py-1.5 bg-bg-subtle border border-border rounded text-sm text-text-dim hover:text-text flex items-center gap-1.5"
        >
          <RefreshCw size={12} /> 刷新状态
        </button>
      </Section>

      {/* 关于 */}
      <Section title="关于">
        <div className="text-sm text-text-dim space-y-1">
          <div>MATH_RAG v2.0.0 · 现代化 SPA</div>
          <div>技术栈: FastAPI + Qdrant + Ollama bge-m3 + DeepSeek + React + TypeScript + Tailwind + KaTeX</div>
          <div>支持: 中英双语 · LaTeX 公式 · 罗马数字章节 · 扫描版 PDF (OCR) · 同义词扩展 · 可选 Rerank</div>
        </div>
      </Section>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-6 p-4 bg-bg-panel border border-border-subtle rounded-lg">
      <h2 className="text-sm font-semibold text-text-dim uppercase tracking-wider mb-3">{title}</h2>
      {children}
    </div>
  )
}

function Row({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className="flex items-center justify-between py-1.5 text-sm">
      <span className="text-text-dim">{label}</span>
      <span className={clsx(
        'flex items-center gap-1.5',
        ok === true ? 'text-accent-teal' : ok === false ? 'text-accent-red' : 'text-text',
      )}>
        {ok === true && <Check size={12} />}
        {ok === false && <X size={12} />}
        {value}
      </span>
    </div>
  )
}

function Toggle({ label, desc, value, onChange, disabled }: {
  label: string; desc?: string; value: boolean; onChange: (v: boolean) => void; disabled?: boolean
}) {
  return (
    <div className="flex items-center justify-between py-2">
      <div>
        <div className="text-sm text-text">{label}</div>
        {desc && <div className="text-xs text-text-faint mt-0.5">{desc}</div>}
      </div>
      <button
        onClick={() => !disabled && onChange(!value)}
        disabled={disabled}
        className={clsx(
          'w-10 h-5 rounded-full transition-colors relative',
          value ? 'bg-accent' : 'bg-bg-subtle',
          disabled && 'opacity-50 cursor-not-allowed',
        )}
      >
        <div className={clsx(
          'absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform',
          value ? 'translate-x-5' : 'translate-x-0.5',
        )} />
      </button>
    </div>
  )
}
