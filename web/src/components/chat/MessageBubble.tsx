import { useState } from 'react'
import { ChevronDown, ChevronUp, User, Bot, Copy, Check } from 'lucide-react'
import type { ChatMessage } from '@/types/api'
import { Markdown } from '@/components/Markdown'
import { formatDuration, formatTime } from '@/lib/utils'
import { clsx } from 'clsx'

interface MessageBubbleProps {
  msg: ChatMessage
  onEvidenceClick?: (evidence: string) => void
}

export function MessageBubble({ msg, onEvidenceClick }: MessageBubbleProps) {
  const [showEvidence, setShowEvidence] = useState(false)
  const [copied, setCopied] = useState(false)
  const isUser = msg.role === 'user'

  const handleCopy = async () => {
    await navigator.clipboard.writeText(msg.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className={clsx(
      'flex gap-3 animate-slide-up',
      isUser ? 'flex-row-reverse' : 'flex-row',
    )}>
      <div className={clsx(
        'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5',
        isUser ? 'bg-[#C18C5D] text-white' : 'bg-[#E6DCCD]/65 text-accent-teal border border-border/70',
      )}>
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>

      <div className={clsx(
        'flex-1 min-w-0 max-w-[85%]',
        isUser ? 'flex flex-col items-end' : 'flex flex-col items-start',
      )}>
        <div className={clsx(
          'rounded-[1.6rem] px-4 py-3 inline-block max-w-full shadow-[0_6px_20px_-16px_rgba(93,112,82,.45)]',
          isUser
            ? 'bg-[#C18C5D] text-white rounded-tr-md'
            : 'bg-bg-panel border border-border/70 text-text rounded-tl-md',
        )}>
          {isUser ? (
            <div className="whitespace-pre-wrap break-words text-sm leading-relaxed">{msg.content}</div>
          ) : (
            <Markdown content={msg.content} className="text-sm leading-relaxed" />
          )}
        </div>

        {/* 元数据 + 操作 */}
        <div className="flex items-center gap-2 text-xs text-text-faint mt-1 px-1">
          <span>{formatTime(msg.timestamp)}</span>
          {msg.used_llm && msg.model && (
            <span className="text-accent-teal">· {msg.model}</span>
          )}
          {msg.duration_ms !== undefined && (
            <span>· {formatDuration(msg.duration_ms)}</span>
          )}
          {!isUser && msg.content && (
            <button
              onClick={handleCopy}
              className="hover:text-text"
              title="复制"
            >
              {copied ? <Check size={12} /> : <Copy size={12} />}
            </button>
          )}
        </div>

        {/* 证据折叠 */}
        {!isUser && msg.evidence && (
          <div className="mt-1.5 max-w-full">
            <button
              onClick={() => setShowEvidence(s => !s)}
              className="text-xs text-text-faint hover:text-text flex items-center gap-1 px-1"
            >
              {showEvidence ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              来源（{msg.evidence.length} 字符）
            </button>
            {showEvidence && (
              <div className="mt-1.5 p-3 bg-bg rounded-2xl border border-border-subtle text-xs text-text-dim max-w-full overflow-x-auto">
                <pre className="whitespace-pre-wrap font-mono leading-relaxed">
                  {msg.evidence.slice(0, 1500)}
                  {msg.evidence.length > 1500 && '…（已截断）'}
                </pre>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
