import { useEffect, useState } from 'react'
import { api, type Turn } from './api'
import { DocumentPreview } from './DocumentPreview'
import { MarkdownText } from './MarkdownText'

type Props = { chatId: string; turn: Turn; busy: boolean; revise: () => void }

export function DocumentCard({ chatId, turn, busy, revise }: Props) {
  const [preview, setPreview] = useState(false)
  const path = `chats/${chatId}/files/${turn.fileId}`
  const [loaded, setLoaded] = useState('')
  const report = turn.report || loaded
  useEffect(() => {
    if (turn.report !== '' || loaded) return
    const request = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const result = await api<{ report: string }>(path + '/review', { signal: request.signal })
        if (result.report && !request.signal.aborted) { setLoaded(result.report); return }
      } catch { }
      if (!request.signal.aborted) timer = setTimeout(poll, 3000)
    }
    void poll()
    return () => { request.abort(); clearTimeout(timer) }
  }, [path, turn.report, loaded])

  return <section className="document-card"><h3>{turn.documentTitle}</h3>
    <small>DOCX · Готов к скачиванию</small>
    <button className="preview-button" onClick={() => setPreview(true)}>Предпросмотр</button>
    {preview && <DocumentPreview pdfUrl={'/api/' + path + '/preview'} title={turn.documentTitle || 'Документ'}
      fallback={turn.preview} close={() => setPreview(false)} />}
    <h4>Результат проверки</h4>{report ? <MarkdownText text={report} /> : turn.report === '' ?
      <div className="loading" role="status"><span className="spinner" />Проверяем документ…</div> : <p>Отчёт пока не получен.</p>}
    <div className="actions"><a href={'/api/' + path} download>Скачать DOCX</a>
      <button disabled={busy} onClick={revise}>Доработать</button></div>
    {report && <small>Замечания ИИ носят предварительный характер.</small>}
  </section>
}
