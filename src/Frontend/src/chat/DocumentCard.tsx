import { useState } from 'react'
import { usePolling } from '../shared/usePolling'
import { fetchReview, requestReview, type ReviewStatus } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import type { Turn } from './chatTypes'
import { DocumentPreview } from '../documents/DocumentPreview'
import { MarkdownText } from './MarkdownText'

type Props = { chatId: string; turn: Turn; busy: boolean; canRevise: boolean; revise: () => void }
export function DocumentCard({ chatId, turn, busy, canRevise, revise }: Props) {
  const [preview, setPreview] = useState(false)
  const path = `chats/${chatId}/files/${turn.fileId}`
  const review = useDocumentReview(path + '/review', turn)
  return (
    <section className="document-card">
      <h3>{turn.documentTitle}</h3>
      <small>DOCX · Готов к скачиванию</small>
      <button className="preview-button" onClick={() => setPreview(true)}>
        Предпросмотр
      </button>
      {preview && <DocumentPreview path={path} title={turn.documentTitle || 'Документ'} close={() => setPreview(false)} />}
      {review.report && (
        <>
          <h4>Результат проверки</h4>
          <MarkdownText text={review.report} />
        </>
      )}
      {review.pending && (
        <div className="loading" role="status">
          <span className="spinner" />
          Проверяем документ…
        </div>
      )}
      {review.error && (
        <div role="alert">
          {review.error}
          {review.retry && <button onClick={review.retry}>Повторить запрос статуса</button>}
        </div>
      )}
      <div className="actions">
        <a href={'/api/' + path} download>
          Скачать DOCX
        </a>
        {canRevise && (
          <button disabled={busy} onClick={revise}>
            Доработать
          </button>
        )}
        {review.available && (
          <button type="button" onClick={review.request}>
            {review.failed ? 'Повторить проверку в GigaChat' : 'Проверить в GigaChat'}
          </button>
        )}
      </div>
      {review.available && <small>Для проверки в GigaChat будет отправлена обезличенная копия документа.</small>}
      {review.report && <small>Замечания ИИ носят предварительный характер.</small>}
    </section>
  )
}

const reviewIntervalMs = 3000
function isPending(status: ReviewStatus) {
  return status.state === 'Pending'
}

function useDocumentReview(path: string, turn: Turn) {
  const [result, setResult] = useState<ReviewStatus>()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const initial = result ?? { state: turn.reviewState, report: turn.report }
  const poll = usePolling({
    path: initial.state === 'Pending' ? path : null,
    load: fetchReview,
    pending: isPending,
    intervalMs: reviewIntervalMs,
  })
  const status = poll.value ?? initial
  const pending = status.state === 'Pending' && !poll.error
  const failed = status.state === 'Failed'
  const report = status.state === 'Completed' ? status.report : null

  async function request() {
    setSending(true)
    setError('')
    try {
      const status = await requestReview(path)
      poll.reload()
      if (status.state === 'NotRequested') throw new Error('Проверка этого файла недоступна.')
      setResult(status)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setSending(false)
    }
  }

  return {
    request,
    report,
    failed,
    pending: sending || pending,
    available: !sending && !pending && !report && !poll.error,
    retry: poll.error ? poll.reload : undefined,
    error: poll.error || error || (failed && !sending ? status.report : null),
  }
}
