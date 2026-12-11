import { useEffect, useRef, useState } from 'react'
import { request } from './api'
import { DocxViewer } from './DocxViewer'

const DOCUMENT_PREVIEW_LOAD_FAILED = 'Не удалось загрузить документ для предпросмотра.'

type Props = { title: string; close: () => void } & (
  { file: Blob | ArrayBuffer; path?: never } | { path: string; file?: never }
)

export function DocumentPreview({ file, path, title, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [downloaded, setDownloaded] = useState<Blob>()
  const [failed, setFailed] = useState(false)

  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    request(path, { signal: controller.signal }).then(response => response.blob()).then(blob => {
      if (!controller.signal.aborted) setDownloaded(blob)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [path])

  const docx = file ?? downloaded
  return <dialog className="preview-dialog" ref={dialog} aria-label={title} onCancel={close}>
    <div className="preview-heading"><strong>{title}</strong><button onClick={close}>Закрыть</button></div>
    {docx && <DocxViewer file={docx} title={title} />}
    {!docx && !failed && <div className="loading" role="status"><span className="spinner" aria-hidden="true" />Готовлю предпросмотр…</div>}
    {failed && <p role="alert">{DOCUMENT_PREVIEW_LOAD_FAILED}</p>}
  </dialog>
}
