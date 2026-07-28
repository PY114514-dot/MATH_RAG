/**
 * 全局状态管理（zustand）
 * - appState: 健康 / 文档库 / 加载态
 * - chatSessions: 聊天会话（持久化到 localStorage）
 * - settings: 偏好（持久化）
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { ChatSession, HealthStatus, RagStats, Source } from '@/types/api'
import { api } from '@/lib/api'

// ============ App Store ============
interface AppState {
  health: HealthStatus | null
  sources: Source[]
  stats: RagStats | null
  loading: { [k: string]: boolean }
  toast: { id: number; message: string; type: 'info' | 'success' | 'error' } | null

  refreshHealth: () => Promise<void>
  refreshSources: () => Promise<void>
  setLoading: (key: string, on: boolean) => void
  showToast: (message: string, type?: 'info' | 'success' | 'error') => void
  clearToast: () => void
}

export const useAppStore = create<AppState>((set, get) => ({
  health: null,
  sources: [],
  stats: null,
  loading: {},
  toast: null,

  refreshHealth: async () => {
    try {
      const health = await api.health()
      const sources = await api.listSources()
      set({ health, sources: sources.sources, stats: health.stats })
    } catch (e) {
      console.error('refreshHealth failed', e)
    }
  },
  refreshSources: async () => {
    const r = await api.listSources()
    set({ sources: r.sources })
  },
  setLoading: (key, on) => set(s => ({ loading: { ...s.loading, [key]: on } })),
  showToast: (message, type = 'info') => {
    const id = Date.now()
    set({ toast: { id, message, type } })
    setTimeout(() => {
      if (get().toast?.id === id) set({ toast: null })
    }, 3500)
  },
  clearToast: () => set({ toast: null }),
}))

// ============ Chat Sessions Store（持久化到 localStorage）============
interface ChatState {
  sessions: ChatSession[]
  currentId: string | null

  newSession: () => string
  switchSession: (id: string) => void
  deleteSession: (id: string) => void
  renameSession: (id: string, title: string) => void
  appendMessage: (sessionId: string, msg: any) => void
  updateLastMessage: (sessionId: string, patch: any) => void
  getCurrent: () => ChatSession | null
  clearAll: () => void
}

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
      sessions: [],
      currentId: null,

      newSession: () => {
        const id = 's_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
        const session: ChatSession = {
          id,
          title: '新对话',
          messages: [],
          createdAt: Date.now(),
          updatedAt: Date.now(),
        }
        set(s => ({ sessions: [session, ...s.sessions], currentId: id }))
        return id
      },
      switchSession: (id) => set({ currentId: id }),
      deleteSession: (id) => set(s => ({
        sessions: s.sessions.filter(x => x.id !== id),
        currentId: s.currentId === id ? (s.sessions.find(x => x.id !== id)?.id || null) : s.currentId,
      })),
      renameSession: (id, title) => set(s => ({
        sessions: s.sessions.map(x => x.id === id ? { ...x, title } : x),
      })),
      appendMessage: (sessionId, msg) => set(s => ({
        sessions: s.sessions.map(x => x.id === sessionId
          ? { ...x, messages: [...x.messages, msg], updatedAt: Date.now() }
          : x),
      })),
      updateLastMessage: (sessionId, patch) => set(s => ({
        sessions: s.sessions.map(x => {
          if (x.id !== sessionId || x.messages.length === 0) return x
          const messages = [...x.messages]
          messages[messages.length - 1] = { ...messages[messages.length - 1], ...patch }
          return { ...x, messages, updatedAt: Date.now() }
        }),
      })),
      getCurrent: () => {
        const { sessions, currentId } = get()
        return sessions.find(s => s.id === currentId) || null
      },
      clearAll: () => set({ sessions: [], currentId: null }),
    }),
    { name: 'mathrag_chat_v1' },
  ),
)

// ============ Settings Store（持久化）============
interface Settings {
  expandQuery: boolean
  rerank: boolean
  searchMode: 'hybrid' | 'vector' | 'bm25'
  topK: number
  useLlm: boolean
  theme: 'dark' | 'light'
}

interface SettingsState extends Settings {
  set: <K extends keyof Settings>(k: K, v: Settings[K]) => void
}

export const useSettings = create<SettingsState>()(
  persist(
    (set) => ({
      expandQuery: true,
      rerank: false,
      searchMode: 'hybrid',
      topK: 5,
      useLlm: true,
      theme: 'dark',
      set: (k, v) => set({ [k]: v } as any),
    }),
    { name: 'mathrag_settings_v1' },
  ),
)
