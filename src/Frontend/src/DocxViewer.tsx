import { useEffect, useRef, useState } from 'react'

const DOCX_RENDER_FAILED = 'Не удалось показать макет DOCX.'

const frameDocument = `<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="light">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: blob:; font-src data: blob:; style-src 'unsafe-inline'">
  <style>body{margin:0;background:#e2e8f0;color:#191e28}.word-component{background:#e7e7f2;color:#404080;border-radius:3px}
  p[data-paragraph]{cursor:text}p[contenteditable]:focus{outline:none}</style><body></body>`

export function DocxViewer({ file, title, className, onRender }: {
  file?: Blob | ArrayBuffer; title: string; className?: string; onRender?: (body: HTMLElement) => void
}) {
  const frame = useRef<HTMLIFrameElement>(null)
  const afterRender = useRef(onRender)
  afterRender.current = onRender
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const page = frame.current?.contentDocument
    if (!file || !ready || !page) return
    const body = page.createElement('div')
    const styles = page.createElement('div')
    let active = true
    setFailed(false)
    page.body.replaceChildren(styles, body)
    void import('docx-preview').then(async ({ renderAsync }) => {
      if (!active) return
      await renderAsync(file, body, styles, { experimental: true, useBase64URL: true, renderAltChunks: false })
      if (active) afterRender.current?.(body)
    }).catch(() => { if (active) setFailed(true) })
    return () => { active = false; body.remove(); styles.remove() }
  }, [file, ready])

  return <>{failed && <p role="alert">{DOCX_RENDER_FAILED}</p>}
    <iframe className={className} title={title} ref={frame} sandbox="allow-same-origin"
      onLoad={() => setReady(true)} srcDoc={frameDocument} /></>
}
