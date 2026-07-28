/**
 * 工具函数集合
 */

// ============ 文本处理 ============
export function truncate(s: string, n: number, suffix = '…'): string {
  if (!s) return ''
  return s.length > n ? s.slice(0, n) + suffix : s
}

export function highlightQuery(text: string, query: string): string {
  if (!query.trim()) return text
  // 简单高亮：把 query 里的关键词包成 <mark>
  const terms = query
    .split(/\s+/)
    .map(t => t.trim())
    .filter(t => t.length >= 2)
  let result = text
  for (const term of terms) {
    const safe = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    result = result.replace(new RegExp(safe, 'gi'), m => `<mark>${m}</mark>`)
  }
  return result
}

export function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

// ============ 时间 ============
export function formatTime(ts: number): string {
  const d = new Date(ts)
  const now = Date.now()
  const diff = now - ts
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return d.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })
}

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} s`
}

// ============ ID ============
export function newId(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
}

// ============ 类型图标映射 ============
export const TYPE_ICONS: Record<string, string> = {
  chapter: '📘',
  section: '📗',
  theorem: '📐',
  lemma: '📏',
  proposition: '📎',
  corollary: '📌',
  definition: '📝',
  remark: '💬',
  example: '📋',
  conjecture: '❓',
  property: '🔖',
  notation: '🏷️',
  assumption: '⚙️',
  claim: '💡',
  fact: '✅',
  observation: '👁️',
  problem: '❓',
  exercise: '✏️',
  question: '❔',
  formula_block: '∑',
  proof: '☑',
}

// ============ 文件大小 ============
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / 1024 / 1024).toFixed(1) + ' MB'
}
