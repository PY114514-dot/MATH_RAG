import { useState, useRef, useEffect, KeyboardEvent } from 'react'
import { Send, Sparkles, StopCircle, Trash2, Download } from 'lucide-react'
import { api } from '@/lib/api'
import { useAppStore, useChatStore, useSettings } from '@/store'
import { newId } from '@/lib/utils'
import { MessageBubble } from '@/components/chat/MessageBubble'
import type { ChatMessage } from '@/types/api'

const QUICK_PROMPTS = [
  '总结一下当前文档库的主题',
  '查找所有关于 Cauchy-Schwarz 的内容',
  '解释 Theorem 1.1',
  '证明线性代数的核心定理',
]

export function ChatView() {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const messagesRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const sessions = useChatStore(s => s.sessions)
  const currentId = useChatStore(s => s.currentId)
  const appendMessage = useChatStore(s => s.appendMessage)
  const updateLastMessage = useChatStore(s => s.updateLastMessage)
  const renameSession = useChatStore(s => s.renameSession)
  const deleteSession = useChatStore(s => s.deleteSession)
  const showToast = useAppStore(s => s.showToast)
  const setLoading = useAppStore(s => s.setLoading)

  const useLlm = useSettings(s => s.useLlm)
  const expand = useSettings(s => s.expandQuery)
  const rerank = useSettings(s => s.rerank)

  const current = sessions.find(s => s.id === currentId)
  const messages = current?.messages || []

  // 自动滚动到底
  useEffect(() => {
    if (messagesRef.current) {
      messagesRef.current.scrollTop = messagesRef.current.scrollHeight
    }
  }, [messages.length, messages[messages.length - 1]?.content])

  // 启动时聚焦输入框
  useEffect(() => {
    inputRef.current?.focus()
  }, [currentId])

  const send = async (text: string = input.trim()) => {
    if (!text || busy) return
    if (!currentId) return

    const userMsg: ChatMessage = {
      id: newId(),
      role: 'user',
      content: text,
      timestamp: Date.now(),
    }
    const assistantMsg: ChatMessage = {
      id: newId(),
      role: 'assistant',
      content: '',
      timestamp: Date.now(),
    }

    appendMessage(currentId, userMsg)
    appendMessage(currentId, assistantMsg)
    setInput('')
    setBusy(true)
    setLoading('chat', true)

    // 自动从首条用户消息给 session 命名
    if (current && current.messages.length === 0) {
      renameSession(currentId, text.slice(0, 30) + (text.length > 30 ? '…' : ''))
    }

    const t0 = Date.now()
    try {
      const data = await api.chat({
        query: text,
        use_llm: useLlm,
        expand,
        rerank,
      })
      updateLastMessage(currentId, {
        content: data.answer || '（空回答）',
        evidence: data.evidence,
        used_llm: data.used_llm,
        model: data.model,
        duration_ms: Date.now() - t0,
      })
      if (data.error) {
        showToast('LLM 失败：' + data.error, 'error')
      }
    } catch (e: any) {
      updateLastMessage(currentId, {
        content: `❌ 错误：${e.message || e}`,
        duration_ms: Date.now() - t0,
      })
    } finally {
      setBusy(false)
      setLoading('chat', false)
    }
  }

  const stop = () => {
    abortRef.current?.abort()
    setBusy(false)
    setLoading('chat', false)
  }

  const clearCurrent = () => {
    if (!currentId) return
    if (!confirm('确认清空当前对话？')) return
    deleteSession(currentId)
    setTimeout(() => useChatStore.getState().newSession(), 100)
  }

  const exportChat = () => {
    if (!current || messages.length === 0) return
    const text = messages.map(m =>
      `[${new Date(m.timestamp).toLocaleString('zh-CN')}] ${m.role === 'user' ? '你' : 'AI'}:\n${m.content}\n`
    ).join('\n---\n\n')
    const blob = new Blob([text], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${current.title}_${Date.now()}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* 工具栏 */}
      <div className="h-12 border-b border-border-subtle/80 bg-bg-panel/40 flex items-center px-5 gap-2 text-xs">
        <span className="text-text-dim">
          {current ? current.title : '无对话'}
          {current && messages.length > 0 && ` · ${messages.length} 条消息`}
        </span>
        <div className="flex-1" />
        {useLlm && (
          <span className="text-accent-teal flex items-center gap-1">
            <Sparkles size={12} /> DeepSeek
          </span>
        )}
        {!useLlm && (
          <span className="text-text-faint">检索模式（无 LLM）</span>
        )}
        <button
          onClick={exportChat}
          disabled={!messages.length}
          className="text-text-faint hover:text-text disabled:opacity-30 p-1"
          title="导出为 Markdown"
        >
          <Download size={14} />
        </button>
        <button
          onClick={clearCurrent}
          disabled={!messages.length}
          className="text-text-faint hover:text-accent-red disabled:opacity-30 p-1"
          title="清空对话"
        >
          <Trash2 size={14} />
        </button>
      </div>

      {/* 消息区 */}
      <div ref={messagesRef} className="flex-1 overflow-y-auto px-5 sm:px-8 py-8 space-y-6">
        {messages.length === 0 && (
          <div className="h-full flex flex-col items-center justify-center text-text-dim text-center">
            <div className="w-16 h-16 grid place-items-center rounded-[30%_70%_70%_30%_/_30%_30%_70%_70%] bg-[#E6DCCD]/70 text-3xl mb-5 shadow-[0_10px_30px_-15px_rgba(193,140,93,.6)]">💬</div>
            <div className="font-display text-3xl font-bold mb-2 text-text">从一个问题开始</div>
            <div className="text-sm mb-7">向你的数学文献库提问、追溯定义或梳理证明。</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-2xl">
              {QUICK_PROMPTS.map(p => (
                <button
                  key={p}
                  onClick={() => send(p)}
                  className="text-left px-4 py-3 organic-card border border-border/70 bg-bg-panel hover:-translate-y-0.5 hover:border-accent hover:bg-[#F8F7F0] text-sm"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map(m => (
          <MessageBubble key={m.id} msg={m} />
        ))}
      </div>

      {/* 输入区 */}
      <div className="border-t border-border-subtle bg-bg-panel/70 p-4 sm:p-5">
        <div className="max-w-4xl mx-auto flex gap-2 items-end">
          <textarea
            ref={inputRef}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            placeholder="输入问题（Shift+Enter 换行）..."
            rows={1}
            className="flex-1 resize-none bg-bg border border-border rounded-[1.5rem] px-4 py-3 text-sm
                       text-text placeholder-text-faint focus:outline-none focus:border-accent
                       max-h-32 min-h-[40px]"
            style={{ height: 'auto' }}
            onInput={e => {
              const t = e.currentTarget
              t.style.height = 'auto'
              t.style.height = Math.min(t.scrollHeight, 128) + 'px'
            }}
          />
          {busy ? (
            <button
              onClick={stop}
              className="h-12 px-5 bg-accent-red text-white rounded-full flex items-center gap-1.5 text-sm shadow-[0_5px_16px_-7px_rgba(168,84,72,.55)]"
            >
              <StopCircle size={16} />停止
            </button>
          ) : (
            <button
              onClick={() => send()}
              disabled={!input.trim()}
              className="h-12 px-5 bg-accent text-white rounded-full flex items-center gap-1.5 text-sm shadow-[0_5px_16px_-7px_rgba(93,112,82,.55)]
                         disabled:opacity-40 hover:scale-105 hover:bg-accent/90"
            >
              <Send size={16} />发送
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
