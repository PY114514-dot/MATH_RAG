import ReactMarkdown from 'react-markdown'
import remarkMath from 'remark-math'
import remarkGfm from 'remark-gfm'
import rehypeKatex from 'rehype-katex'

interface MarkdownProps {
  content: string
  className?: string
}

/**
 * Markdown 渲染：支持 GFM + KaTeX 公式 + 代码块
 */
export function Markdown({ content, className }: MarkdownProps) {
  return (
    <div className={className}>
      <ReactMarkdown
        remarkPlugins={[remarkMath, remarkGfm]}
        rehypePlugins={[rehypeKatex]}
        components={{
          p: ({ children }) => <p className="my-2 leading-relaxed">{children}</p>,
          h1: ({ children }) => <h1 className="text-xl font-bold mt-3 mb-2 text-text">{children}</h1>,
          h2: ({ children }) => <h2 className="text-lg font-bold mt-3 mb-2 text-text">{children}</h2>,
          h3: ({ children }) => <h3 className="text-base font-semibold mt-2 mb-1 text-text">{children}</h3>,
          ul: ({ children }) => <ul className="my-2 list-disc list-inside space-y-0.5">{children}</ul>,
          ol: ({ children }) => <ol className="my-2 list-decimal list-inside space-y-0.5">{children}</ol>,
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          code: ({ className, children }) => {
            const isBlock = className?.includes('language-')
            return isBlock ? (
              <code className="block bg-bg p-3 rounded font-mono text-xs overflow-x-auto my-2">
                {children}
              </code>
            ) : (
              <code className="bg-bg-subtle text-accent-teal px-1.5 py-0.5 rounded text-[0.85em] font-mono">
                {children}
              </code>
            )
          },
          pre: ({ children }) => <>{children}</>,
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-accent/40 pl-3 my-2 text-text-dim italic">
              {children}
            </blockquote>
          ),
          a: ({ children, href }) => (
            <a href={href} target="_blank" rel="noreferrer" className="text-accent hover:underline">
              {children}
            </a>
          ),
          table: ({ children }) => (
            <table className="my-2 border-collapse border border-border text-sm">
              {children}
            </table>
          ),
          th: ({ children }) => (
            <th className="border border-border bg-bg-subtle px-2 py-1 text-left">{children}</th>
          ),
          td: ({ children }) => (
            <td className="border border-border px-2 py-1">{children}</td>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
