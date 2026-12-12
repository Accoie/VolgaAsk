import { useEffect, useRef, useState } from 'react'
import { request } from './api'
import { DocxViewer } from './DocxViewer'

const DOCUMENT_PREVIEW_LOAD_FAILED = 'Не удалось загрузить документ для предпросмотра.'

type Props = { title: string; close: () => void } & (
  { file: Blob | ArrayBuffer; path?: never; format?: 'docx' }
  | { path: string; file?: never; format?: 'docx' | 'pdf' }
)

export function DocumentPreview({ file, path, title, close, format = 'docx' }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [downloaded, setDownloaded] = useState<Blob>()
  const [pdfUrl, setPdfUrl] = useState<string>()
  const [failed, setFailed] = useState(false)

  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let objectUrl: string | undefined
    request(path, { signal: controller.signal }).then(response => response.blob()).then(blob => {
      if (controller.signal.aborted) return
      if (format === 'docx') {
        setDownloaded(blob)
        return
      }
      if (blob.type !== 'application/pdf') throw new Error(DOCUMENT_PREVIEW_LOAD_FAILED)
      objectUrl = URL.createObjectURL(blob)
      setPdfUrl(objectUrl)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path, format])

  const docx = file ?? downloaded
  return <dialog className="preview-dialog" ref={dialog} aria-label={title} onCancel={close}>
    <div className="preview-heading">
      <strong>{title}</strong>
      <div className="actions">
        {pdfUrl && path && <a href={`/api/${path}?download=true`}>Скачать PDF</a>}
        <button type="button" onClick={close}>Закрыть</button>
      </div>
    </div>
    {docx && <DocxViewer file={docx} title={title} />}
    {pdfUrl && <iframe src={pdfUrl} title={title} />}
    {!docx && !pdfUrl && !failed && <div className="loading" role="status"><span className="spinner" aria-hidden="true" />Готовлю предпросмотр…</div>}
    {failed && <p role="alert">{DOCUMENT_PREVIEW_LOAD_FAILED}</p>}
  </dialog>
}
