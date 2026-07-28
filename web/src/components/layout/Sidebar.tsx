import { BookOpen, ClipboardCheck, Menu, Search, Settings, Sigma } from 'lucide-react'
import type { TabId } from '@/App'
import { useChatStore } from '@/store'
import { formatTime } from '@/lib/utils'
import { clsx } from 'clsx'

interface SidebarProps { activeTab: TabId; onTabChange: (tab: TabId) => void }

const tabs: { id: TabId; label: string; icon: typeof Menu }[] = [
  { id: 'chat', label: '对话', icon: Sigma },
  { id: 'search', label: '搜索', icon: Search },
  { id: 'library', label: '文献库', icon: BookOpen },
  { id: 'review', label: '人工审核', icon: ClipboardCheck },
  { id: 'settings', label: '设置', icon: Settings },
]

export function Sidebar({ activeTab, onTabChange }: SidebarProps) {
  const sessions = useChatStore(state => state.sessions)
  const currentId = useChatStore(state => state.currentId)
  const newSession = useChatStore(state => state.newSession)
  const switchSession = useChatStore(state => state.switchSession)
  const deleteSession = useChatStore(state => state.deleteSession)

  return <aside className="absolute inset-y-0 left-0 z-30 w-64 border border-border/70 bg-bg-panel/95 backdrop-blur-sm organic-card flex flex-col flex-shrink-0 overflow-hidden shadow-[0_18px_40px_-22px_rgba(93,112,82,.45)] md:static md:bg-bg-panel/80 md:shadow-none">
    <div className="p-3 border-b border-border-subtle/80"><div className="px-3 pb-3 font-display text-lg font-bold text-text">研究小径</div>{tabs.map(tab => <button key={tab.id} onClick={() => onTabChange(tab.id)} className={clsx('w-full flex items-center gap-3 px-3 py-2.5 rounded-full text-sm transition-all', activeTab === tab.id ? 'bg-accent text-white shadow-[0_5px_16px_-7px_rgba(93,112,82,.55)]' : 'text-text-dim hover:bg-bg-subtle hover:text-text')}><tab.icon size={16} /><span>{tab.label}</span></button>)}</div>
    {activeTab === 'chat' && <div className="flex-1 flex flex-col overflow-hidden"><div className="p-2 flex items-center justify-between border-b border-border-subtle"><span className="text-xs text-text-dim uppercase tracking-wider">对话历史</span><button onClick={() => newSession()} className="text-xs text-accent hover:underline">+ 新建</button></div><div className="flex-1 overflow-y-auto p-2 space-y-1">{sessions.length === 0 && <div className="text-xs text-text-faint p-2">暂无对话</div>}{sessions.map(session => <div key={session.id} onClick={() => switchSession(session.id)} className={clsx('group px-2 py-2 rounded cursor-pointer text-sm transition-colors', session.id === currentId ? 'bg-accent/15 text-text' : 'text-text-dim hover:bg-bg-subtle hover:text-text')}><div className="flex items-center justify-between"><span className="truncate flex-1">{session.title}</span><button onClick={event => { event.stopPropagation(); deleteSession(session.id) }} className="opacity-0 group-hover:opacity-100 text-text-faint hover:text-accent-red text-xs ml-2" title="删除">×</button></div><div className="text-xs text-text-faint mt-0.5">{formatTime(session.updatedAt)}</div></div>)}</div></div>}
    <div className="p-4 border-t border-border-subtle text-xs text-text-faint"><div className="font-display font-bold text-text-dim">MATH_RAG</div><div>你的数学研究工作台</div></div>
  </aside>
}
