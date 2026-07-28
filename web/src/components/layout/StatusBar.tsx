import { useAppStore } from '@/store'

export function StatusBar() {
  const stats = useAppStore(s => s.stats)
  const health = useAppStore(s => s.health)
  const loading = useAppStore(s => s.loading)

  const loadingCount = Object.values(loading).filter(Boolean).length

  return (
    <footer className="h-7 px-6 flex items-center text-xs text-text-faint gap-3 flex-shrink-0 relative z-10">
      <span>● MATH_RAG</span>
      <span className="text-text-dim">
        {stats ? `${stats.chunks} 块 · ${stats.structures} 结构` : '...'}
      </span>
      <span className="text-text-dim">
        DeepSeek: <span className={health?.deepseek?.status === 'ok' ? 'text-accent-teal' : 'text-accent-red'}>
          {health?.deepseek?.status || 'unknown'}
        </span>
      </span>
      <span className="text-text-dim">
        Rerank: <span className={health?.rerank?.loaded ? 'text-accent-teal' : ''}>
          {health?.rerank?.loaded ? 'loaded' : health?.rerank?.enabled ? 'loading' : 'off'}
        </span>
      </span>
      <div className="flex-1" />
      {loadingCount > 0 && <span className="text-accent">处理中 ({loadingCount})</span>}
      <span>v2.0.0</span>
    </footer>
  )
}
