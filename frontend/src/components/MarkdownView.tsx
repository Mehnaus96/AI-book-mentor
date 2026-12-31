import React from 'react'

/** Safe, clean markdown renderer tailored for editorial book answers (zero innerHTML / XSS safe). */
export function MarkdownView({ content, className = '' }: { content: string; className?: string }) {
  const lines = (content || '').split('\n')

  const renderInline = (text: string): React.ReactNode[] => {
    const tokens = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[\d+[^\]]*\])/g)
    return tokens.map((tok, idx) => {
      if (tok.startsWith('**') && tok.endsWith('**')) {
        return <strong key={idx} className="font-semibold text-[#172033]">{tok.slice(2, -2)}</strong>
      }
      if (tok.startsWith('*') && tok.endsWith('*') && tok.length > 2) {
        return <em key={idx} className="italic text-[#3D475B]">{tok.slice(1, -1)}</em>
      }
      if (tok.startsWith('`') && tok.endsWith('`')) {
        return (
          <code key={idx} className="rounded bg-[#F3EFE7] border border-[#E6DFD3] px-1.5 py-0.5 text-[11.5px] font-mono text-[#7E4912]">
            {tok.slice(1, -1)}
          </code>
        )
      }
      if (/^\[\d+/.test(tok) && tok.endsWith(']')) {
        return (
          <span key={idx} className="inline-flex items-center rounded bg-[#FDF3E4] border border-[#EED4AD] px-1.5 py-0.2 text-[11px] font-mono text-[#965713] ml-0.5">
            {tok}
          </span>
        )
      }
      return <React.Fragment key={idx}>{tok}</React.Fragment>
    })
  }

  const elements: React.ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const raw = lines[i]
    const line = raw.trim()
    if (!line) {
      i++
      continue
    }
    if (line.startsWith('### ')) {
      elements.push(
        <h3 key={i} className="font-editorial text-lg font-medium text-[#172033] mt-3 mb-1.5">
          {renderInline(line.slice(4))}
        </h3>
      )
      i++
      continue
    }
    if (line.startsWith('## ')) {
      elements.push(
        <h2 key={i} className="font-editorial text-xl font-medium text-[#172033] mt-4 mb-2">
          {renderInline(line.slice(3))}
        </h2>
      )
      i++
      continue
    }
    if (line.startsWith('> ')) {
      elements.push(
        <blockquote key={i} className="border-l-2 border-[#B46B1B] bg-[#FDF8F0] pl-3.5 pr-3 py-2 my-2 rounded-r-md text-[14px] text-[#2F394D] italic">
          {renderInline(line.slice(2))}
        </blockquote>
      )
      i++
      continue
    }
    if (line.startsWith('- ') || line.startsWith('* ')) {
      const items: string[] = []
      while (i < lines.length && (lines[i].trim().startsWith('- ') || lines[i].trim().startsWith('* '))) {
        items.push(lines[i].trim().slice(2))
        i++
      }
      elements.push(
        <ul key={`ul-${i}`} className="list-disc pl-5 my-2 space-y-1.5 text-[14.25px] leading-relaxed text-[#2A3346]">
          {items.map((it, j) => <li key={j}>{renderInline(it)}</li>)}
        </ul>
      )
      continue
    }
    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ''))
        i++
      }
      elements.push(
        <ol key={`ol-${i}`} className="list-decimal pl-5 my-2 space-y-1.5 text-[14.25px] leading-relaxed text-[#2A3346]">
          {items.map((it, j) => <li key={j}>{renderInline(it)}</li>)}
        </ol>
      )
      continue
    }
    elements.push(
      <p key={i} className="text-[14.25px] leading-relaxed text-[#2A3346] my-2">
        {renderInline(line)}
      </p>
    )
    i++
  }

  return <div className={`space-y-0.5 ${className}`}>{elements}</div>
}
