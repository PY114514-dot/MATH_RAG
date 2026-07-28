import { PanelLeftClose, PanelLeftOpen, Sparkles } from 'lucide-react'
import { useAppStore } from '@/store'

interface TopBarProps {
  title: string
  sidebarOpen: boolean
  onToggleSidebar: () => void
}

export function TopBar({ title, sidebarOpen, onToggleSidebar }: TopBarProps) {
  const health = useAppStore(s => s.health)
  const stats = health?.stats

  return (
    <header className="h-16 flex items-center px-6 gap-3 flex-shrink-0 relative z-10">
      <button
        onClick={onToggleSidebar}
        className="p-2 rounded-full text-text-dim hover:bg-bg-panel hover:text-accent"
        title={sidebarOpen ? '收起侧栏' : '展开侧栏'}
      >
        {sidebarOpen ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
      </button>

      <div className="flex items-center gap-2 text-sm">
        <span className="w-8 h-8 rounded-[60%_40%_30%_70%_/_60%_30%_70%_40%] bg-accent text-white grid place-items-center shadow-[0_5px_14px_-5px_rgba(93,112,82,.6)]"><Sparkles size={15} /></span>
        <span className="font-display font-bold text-text">MATH_RAG</span>
        <span className="text-text-faint">/</span>
        <span className="text-text">{title}</span>
      </div>

      <div className="flex-1" />

      <div className="hidden sm:flex items-center gap-3 text-xs text-text-dim">
        {stats && (
          <>
            <span title="文档">📄 {stats.documents}</span>
            <span title="文本块">⊟ {stats.chunks}</span>
            <span title="结构">⚐ {stats.structures}</span>
          </>
        )}
        <span className={clsxStatus(health?.deepseek?.status === 'ok')}>
          DeepSeek {health?.deepseek?.status === 'ok' ? '✓' : '✗'}
        </span>
        <span className={clsxStatus(health?.rerank?.loaded)}>
          Rerank {health?.rerank?.loaded ? '✓' : '○'}
        </span>
      </div>
    </header>
  )
}

function clsxStatus(ok: boolean | undefined): string {
  return ok ? 'text-accent-teal' : 'text-text-faint'
}
