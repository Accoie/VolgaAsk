import { PreviewSkeleton } from '../shared/Skeletons'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { downloadBlob } from '../shared/http/client'
import { WorkspaceIcon } from '../shared/WorkspaceIcon'
import { DocxViewer } from './DocxViewer'

const DOCUMENT_PREVIEW_LOAD_FAILED = 'Не удалось загрузить документ для предпросмотра.'

type DocumentPreviewProps = { title: string; onClose: () => void } & (
  | { file: Blob | ArrayBuffer; path?: never; format?: 'docx' }
  | { path: string; file?: never; format?: 'docx' | 'pdf' | 'image' | 'text' }
)

export function DocumentPreview(props: DocumentPreviewProps) {
  return <PreviewDialog key={props.path && props.format + ':' + props.path} {...props} />
}

function PreviewDialog({ file, path, title, onClose, format = 'docx' }: DocumentPreviewProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  const preview = usePreviewFile(path, format)
  const [fitWidth, setFitWidth] = useState(true)
  const content: Preview = file ? { kind: 'docx', file } : preview
  return (
    <dialog className="preview-dialog" ref={dialog} aria-label={title} onCancel={onClose}>
      <PreviewHeading title={title} pdfPath={format === 'pdf' ? path : undefined} onClose={onClose}>
        {format === 'docx' && (
          <button type="button" className="preview-scale" onClick={() => setFitWidth((fit) => !fit)}>
            {fitWidth ? '100%' : 'По ширине'}
          </button>
        )}
      </PreviewHeading>
      <PreviewContent preview={content} title={title} fitWidth={fitWidth} />
    </dialog>
  )
}

type Preview =
  | { kind: 'loading' | 'failed' }
  | { kind: 'docx'; file: Blob | ArrayBuffer }
  | { kind: 'text'; text: string }
  | { kind: 'image' | 'pdf'; url: string }

function PreviewContent({ preview, title, fitWidth }: { preview: Preview; title: string; fitWidth: boolean }) {
  switch (preview.kind) {
    case 'loading':
      return <PreviewSkeleton />
    case 'failed':
      return <p role="alert">{DOCUMENT_PREVIEW_LOAD_FAILED}</p>
    case 'docx':
      return <DocxViewer file={preview.file} title={title} fitWidth={fitWidth} />
    case 'text':
      return <pre className="original-text">{preview.text}</pre>
    case 'image':
      return (
        <div className="original-photo">
          <img src={preview.url} alt={title} />
        </div>
      )
    case 'pdf':
      return <iframe src={preview.url} title={title} />
  }
}

async function preparePreview(blob: Blob, format: NonNullable<DocumentPreviewProps['format']>): Promise<Preview> {
  if (format === 'docx') return { kind: format, file: blob }
  if (format === 'text') {
    const bytes = await blob.arrayBuffer()
    const [first, second] = new Uint8Array(bytes)
    const decoder = new TextDecoder(detectTextEncoding(first, second))
    return { kind: format, text: decoder.decode(bytes) }
  }
  const allowedTypes = format === 'image' ? ['image/png', 'image/jpeg'] : ['application/pdf']
  if (!allowedTypes.includes(blob.type)) throw new Error(DOCUMENT_PREVIEW_LOAD_FAILED)
  return { kind: format, url: URL.createObjectURL(blob) }
}

function usePreviewFile(path: string | undefined, format: NonNullable<DocumentPreviewProps['format']>) {
  const [preview, setPreview] = useState<Preview>({ kind: 'loading' })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let objectUrl: string | undefined
    downloadBlob(path, { signal: controller.signal })
      .then((blob) => preparePreview(blob, format))
      .then((result) => {
        if ('url' in result) {
          if (controller.signal.aborted) return URL.revokeObjectURL(result.url)
          objectUrl = result.url
        }
        if (!controller.signal.aborted) setPreview(result)
      })
      .catch(() => {
        if (!controller.signal.aborted) setPreview({ kind: 'failed' })
      })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path, format])
  return preview
}

function detectTextEncoding(first?: number, second?: number) {
  if (first === 0xff && second === 0xfe) return 'utf-16le'
  if (first === 0xfe && second === 0xff) return 'utf-16be'
  return 'utf-8'
}

function PreviewHeading({ title, pdfPath, onClose, children }: {
  children?: ReactNode
  title: string
  pdfPath?: string
  onClose: () => void
}) {
  return (
    <div className="preview-heading">
      <strong>{title}</strong>
      <div className="actions">
        {children}
        {pdfPath && (
          <a
            className="preview-download"
            href={`/api/${pdfPath}?download=true`}
            aria-label="Скачать PDF"
            title="Скачать PDF"
          >
            <WorkspaceIcon name="download" />
          </a>
        )}
        <button type="button" onClick={onClose}>
          Закрыть
        </button>
      </div>
    </div>
  )
}
