import { useEffect, useState } from 'react'
import { api, errorMessage, post, type Turn } from '../shared/api'
import { DocumentPreview } from '../documents/DocumentPreview'
import { MarkdownText } from './MarkdownText'

type Props = { chatId: string; turn: Turn; busy: boolean; revise: () => void }

export function DocumentCard({ chatId, turn, busy, revise }: Props) {
  const [preview, setPreview] = useState(false)
  const path = `chats/${chatId}/files/${turn.fileId}`
  const review = useDocumentReview(path + '/review', turn.report)

  return <section className="document-card"><h3>{turn.documentTitle}</h3>
    <small>DOCX · Готов к скачиванию</small>
    <button className="preview-button" onClick={() => setPreview(true)}>Предпросмотр</button>
    {preview && <DocumentPreview path={path} title={turn.documentTitle || 'Документ'} close={() => setPreview(false)} />}
    {review.report && <>
      <h4>Результат проверки</h4>
      <MarkdownText text={review.report} />
    </>}
    {review.pending && <div className="loading" role="status">
      <span className="spinner" />Проверяем документ…
    </div>}
    {review.error && <div role="alert">{review.error}</div>}
    <div className="actions"><a href={'/api/' + path} download>Скачать DOCX</a>
      <button disabled={busy} onClick={revise}>Доработать</button>
      {review.available && <button type="button" onClick={review.request}>Проверить в GigaChat</button>}
    </div>
    {review.available && <small>Для проверки в GigaChat будет отправлена обезличенная копия документа.</small>}
    {review.report && <small>Замечания ИИ носят предварительный характер.</small>}
  </section>
}

type ReviewStatus = { report: string | null }

function useDocumentReview(path: string, savedReport?: string) {
  const [result, setResult] = useState<string>()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const report = result ?? savedReport
  const pending = sending || report === ''

  async function request() {
    setSending(true)
    setError('')
    try {
      const status = await api<ReviewStatus>(path, post())
      if (status.report == null) throw new Error('Проверка этого файла недоступна.')
      setResult(status.report)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setSending(false)
    }
  }

  useReviewPolling(path, pending && !sending, setResult)
  return { report, pending, available: !pending && !report, request, error }
}

function useReviewPolling(path: string, pending: boolean, onReport: (report: string) => void) {
  useEffect(() => {
    if (!pending) return
    const controller = new AbortController()
    const { signal } = controller
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const { report } = await api<ReviewStatus>(path, { signal })
        if (signal.aborted) return
        if (report) {
          onReport(report)
          return
        }
      } catch {
        if (signal.aborted) return
      }
      timer = setTimeout(poll, 3000)
    }
    void poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [path, pending, onReport])
}
