import { useEffect, useRef, useState } from 'react'
import { request } from '../shared/api'
import { WorkspaceIcon } from '../shared/WorkspaceIcon'
import { DocxViewer } from './DocxViewer'

const DOCUMENT_PREVIEW_LOAD_FAILED = 'Не удалось загрузить документ для предпросмотра.'

type Props = { title: string; close: () => void } & (
  { file: Blob | ArrayBuffer; path?: never; format?: 'docx' }
  | { path: string; file?: never; format?: 'docx' | 'pdf' | 'image' | 'text' }
)

export function DocumentPreview({ file, path, title, close, format = 'docx' }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  const { downloaded, mediaUrl, text, failed } = usePreviewFile(path, format)
  const docx = file ?? downloaded
  return <dialog className="preview-dialog" ref={dialog} aria-label={title} onCancel={close}>
    <div className="preview-heading">
      <strong>{title}</strong>
      <div className="actions">
        {format === 'pdf' && path && <a className="preview-download" href={`/api/${path}?download=true`}
          aria-label="Скачать PDF" title="Скачать PDF">
          <WorkspaceIcon name="download" />
        </a>}
        <button type="button" onClick={close}>Закрыть</button>
      </div>
    </div>
    {docx && <DocxViewer file={docx} title={title} />}
    {text !== undefined && <pre className="original-text">{text}</pre>}
    {mediaUrl && format === 'image' && <div className="original-photo"><img src={mediaUrl} alt={title} /></div>}
    {mediaUrl && format === 'pdf' && <iframe src={mediaUrl} title={title} />}
    {!docx && !mediaUrl && text === undefined && !failed && <div className="loading" role="status"><span className="spinner" aria-hidden="true" />Готовлю предпросмотр…</div>}
    {failed && <p role="alert">{DOCUMENT_PREVIEW_LOAD_FAILED}</p>}
  </dialog>
}

function usePreviewFile(path: string | undefined, format: Props['format']) {
  const [downloaded, setDownloaded] = useState<Blob>()
  const [mediaUrl, setMediaUrl] = useState<string>()
  const [text, setText] = useState<string>()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setDownloaded(undefined)
    setMediaUrl(undefined)
    setText(undefined)
    setFailed(false)
    if (!path) return
    const controller = new AbortController()
    let objectUrl: string | undefined
    request(path, { signal: controller.signal }).then(response => response.blob()).then(blob => {
      if (controller.signal.aborted) return
      if (format === 'docx') {
        setDownloaded(blob)
        return
      }
      if (format === 'text') {
        return blob.arrayBuffer().then(bytes => {
          const [first, second] = new Uint8Array(bytes)
          const encoding = first === 255 && second === 254 ? 'utf-16le' : first === 254 && second === 255 ? 'utf-16be' : 'utf-8'
          if (!controller.signal.aborted) setText(new TextDecoder(encoding).decode(bytes))
        })
      }
      const allowedTypes = format === 'image' ? ['image/png', 'image/jpeg'] : ['application/pdf']
      if (!allowedTypes.includes(blob.type)) throw new Error(DOCUMENT_PREVIEW_LOAD_FAILED)
      objectUrl = URL.createObjectURL(blob)
      setMediaUrl(objectUrl)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path, format])

  return { downloaded, mediaUrl, text, failed }
}
