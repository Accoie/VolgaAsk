import ReactMarkdown from 'react-markdown'

const legacyDocumentChoice = /^(Выбран документ: )([^`\r\n]+?)(\. Подтверждаете этот выбор\?)$/gm

export function MarkdownText({ text }: { text: string }) {
  const markdown = text.replace(legacyDocumentChoice, '$1`$2`$3')
  return <div className="markdown-text">
    <ReactMarkdown skipHtml disallowedElements={['img']}>{markdown}</ReactMarkdown>
  </div>
}
