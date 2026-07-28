import { useEffect, useState } from 'react'
import { Sidebar } from '@/components/layout/Sidebar'
import { StatusBar } from '@/components/layout/StatusBar'
import { TopBar } from '@/components/layout/TopBar'
import { Toast } from '@/components/layout/Toast'
import { ChatView } from '@/views/ChatView'
import { SearchView } from '@/views/SearchView'
import { LibraryView } from '@/views/LibraryView'
import { ReviewView } from '@/views/ReviewView'
import { SettingsView } from '@/views/SettingsView'
import { useAppStore, useChatStore } from '@/store'

export type TabId = 'chat' | 'search' | 'library' | 'review' | 'settings'

const tabTitles: Record<TabId, string> = {
  chat: '对话',
  search: '搜索',
  library: '文献库',
  review: '人工审核',
  settings: '设置',
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>('chat')
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const refreshHealth = useAppStore(state => state.refreshHealth)
  const newSession = useChatStore(state => state.newSession)
  const currentId = useChatStore(state => state.currentId)

  useEffect(() => { refreshHealth() }, [refreshHealth])
  useEffect(() => { if (!currentId) newSession() }, [currentId, newSession])

  return <div className="h-full flex flex-col bg-bg text-text overflow-hidden relative">
    <div className="pointer-events-none absolute -top-24 right-[18%] h-80 w-80 rounded-[60%_40%_30%_70%_/_60%_30%_70%_40%] bg-[#E6DCCD]/45 blur-3xl" />
    <div className="pointer-events-none absolute -bottom-24 left-[25%] h-64 w-64 rounded-[30%_70%_70%_30%_/_30%_30%_70%_70%] bg-[#D6E0CF]/45 blur-3xl" />
    <TopBar title={tabTitles[activeTab]} sidebarOpen={sidebarOpen} onToggleSidebar={() => setSidebarOpen(open => !open)} />
    <div className="flex-1 flex overflow-hidden relative z-10 px-3 pb-3 gap-3">
      {sidebarOpen && <Sidebar activeTab={activeTab} onTabChange={setActiveTab} />}
      <main className="flex-1 flex flex-col overflow-hidden bg-bg-panel/80 backdrop-blur-sm border border-border/70 organic-card">
        {activeTab === 'chat' && <ChatView />}
        {activeTab === 'search' && <SearchView />}
        {activeTab === 'library' && <LibraryView />}
        {activeTab === 'review' && <ReviewView />}
        {activeTab === 'settings' && <SettingsView />}
      </main>
    </div>
    <StatusBar />
    <Toast />
  </div>
}
