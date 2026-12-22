import { memo } from 'react'
import ReactMarkdown from 'react-markdown'

export const MarkdownText = memo(function MarkdownText({ text }: { text: string }) {
  return (
    <div className="markdown-text">
      <ReactMarkdown skipHtml disallowedElements={['img']}>
        {text}
      </ReactMarkdown>
    </div>
  )
})
