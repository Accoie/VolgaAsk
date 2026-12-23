import { PreviewSkeleton } from '../shared/Skeletons'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'

const DOCX_RENDER_FAILED = 'Не удалось показать макет DOCX.'

const frameDocument = `<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="light">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: blob:; font-src data: blob:; style-src 'unsafe-inline'">
  <style>body{margin:0;background:#e2e8f0;color:#191e28}.word-component{background:#eeeaff;color:#5744bb;border-radius:4px;cursor:pointer}.word-component:is(:hover,.active){background:#6252cc;color:white}
  p[data-paragraph]{cursor:text}p[contenteditable]:focus{outline:none}</style><body></body>`

type DocxViewerProps = {
  file?: Blob | ArrayBuffer
  title: string
  className?: string
  thumbnail?: boolean
  onRender?: (body: HTMLElement) => void
}
export function DocxViewer({ file, title, className, onRender, thumbnail = false }: DocxViewerProps) {
  const { frame, failed, rendered, setReady } = useDocxFrame({ file, onRender, thumbnail })

  return (
    <>
      {failed && <p role="alert">{DOCX_RENDER_FAILED}</p>}
      <div className="docx-frame">
        {!rendered && !failed && <PreviewSkeleton />}
        <iframe
          inert={!rendered}
          tabIndex={thumbnail ? -1 : undefined}
          className={className}
          title={title}
          ref={frame}
          sandbox="allow-same-origin"
          onLoad={() => setReady(true)}
          srcDoc={frameDocument}
        />
      </div>
    </>
  )
}

function useDocxFrame({ file, onRender, thumbnail }: Omit<DocxViewerProps, 'title'>) {
  const frame = useRef<HTMLIFrameElement>(null)
  const afterRender = useRef(onRender)
  useLayoutEffect(() => {
    afterRender.current = onRender
  }, [onRender])
  const [ready, setReady] = useState(false)
  const [rendered, setRendered] = useState(false)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const page = frame.current?.contentDocument
    if (!file || !ready || !page) return
    const body = page.createElement('div')
    const styleContainer = page.createElement('div')
    let observer: ResizeObserver | undefined
    let active = true
    setFailed(false)
    page.body.replaceChildren(styleContainer, body)
    void import('docx-preview')
      .then(async ({ renderAsync }) => {
        if (!active) return
        await renderAsync(file, body, styleContainer, {
          experimental: true,
          useBase64URL: true,
          renderAltChunks: false,
        })
        if (!active) return
        if (thumbnail) observer = fitThumbnail(body)
        afterRender.current?.(body)
        setRendered(true)
      })
      .catch(() => {
        if (active) setFailed(true)
      })
    return () => {
      active = false
      observer?.disconnect()
      body.remove()
      styleContainer.remove()
    }
  }, [file, ready, thumbnail])
  return { frame, failed, rendered, setReady }
}
function fitThumbnail(body: HTMLElement) {
  const page = body.ownerDocument
  const horizontalPaddingPx = 60
  const sheet = body.querySelector<HTMLElement>('section.docx')
  if (sheet) {
    page.documentElement.style.overflow = 'hidden'
    const fitDocumentToFrame = () => {
      body.style.zoom = String(page.documentElement.clientWidth / (sheet.offsetWidth + horizontalPaddingPx))
    }
    const observer = new ResizeObserver(fitDocumentToFrame)
    observer.observe(page.documentElement)
    fitDocumentToFrame()
    return observer
  }
}
