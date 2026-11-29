import { useEffect, useRef, useState } from 'react'

type Props = { pdfUrl: string; title: string; fallback?: string; close: () => void }

export function DocumentPreview({ pdfUrl, title, fallback, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [file, setFile] = useState('')
  const [failed, setFailed] = useState(false)

  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => {
    if (pdfUrl.startsWith('blob:')) {
      setFile(pdfUrl)
      return
    }
    const controller = new AbortController()
    let localUrl = ''
    async function load() {
      const response = await fetch(pdfUrl, { signal: controller.signal })
      if (!response.ok || !response.headers.get('content-type')?.startsWith('application/pdf')) {
        throw new Error('PDF недоступен')
      }
      const blob = await response.blob()
      if (controller.signal.aborted) return
      localUrl = URL.createObjectURL(blob)
      setFile(localUrl)
    }
    void load().catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => {
      controller.abort()
      if (localUrl) URL.revokeObjectURL(localUrl)
    }
  }, [pdfUrl])

  return <dialog className="preview-dialog" ref={dialog} aria-label={title} onCancel={close}>
    <div className="preview-heading"><strong>{title}</strong><button onClick={close}>Закрыть</button></div>
    {file && <iframe title={title} src={file} />}
    {!file && !failed && <div className="loading" role="status"><span className="spinner" aria-hidden="true" />Готовлю предпросмотр…</div>}
    {failed && <><p role="alert">Не удалось открыть предпросмотр PDF.</p>{fallback && <div className="paper">{fallback}</div>}</>}
  </dialog>
}
