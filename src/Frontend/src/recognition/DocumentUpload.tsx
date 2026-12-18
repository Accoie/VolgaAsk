import { useEffect, useRef, useState } from 'react'
import { ApplicationIcon as Icon } from './ApplicationIcon'

export const INVALID_UPLOAD = 'Выберите один файл JPG, PNG, DOCX, PDF или TXT размером до 12 МБ.'
export const MAX_FILE_BYTES = 12 * 1024 * 1024
const FILE_TYPES = new Map([
  ['.jpg', 'image/jpeg'], ['.jpeg', 'image/jpeg'], ['.png', 'image/png'],
  ['.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
  ['.pdf', 'application/pdf'], ['.txt', 'text/plain'],
])
const ACCEPTED_FILES = [...FILE_TYPES.keys()].join(',')

export function documentType(file: File) {
  return FILE_TYPES.get(file.name.slice(file.name.lastIndexOf('.')).toLowerCase())
    ?? (['image/jpeg', 'image/png'].includes(file.type) ? file.type : undefined)
}

const maxTextLength = 60_000

export function DocumentUpload({ file, busy, dragging, error, choose, recognize }: {
  file?: File; busy: boolean; dragging: boolean; error: string
  choose: (files: FileList | null) => void; recognize: (file: File) => void
}) {
  const picker = useRef<HTMLInputElement>(null)
  const [textMode, setTextMode] = useState(false)
  const [text, setText] = useState('')
  useEffect(() => { if (file) setTextMode(false) }, [file])
  const useText = textMode && !busy
  return <section className="application-panel upload-panel"><h1>Новое заявление</h1>
    <div className="management-tabs">
      <button disabled={busy} aria-pressed={!textMode} onClick={() => setTextMode(false)}>Файл или фото</button>
      <button disabled={busy} aria-pressed={textMode} onClick={() => setTextMode(true)}>Вставить текст</button>
    </div>
    {useText ? <textarea aria-label="Текст заявления" placeholder="Вставьте текст заявления…" rows={12}
      value={text} onChange={event => setText(event.target.value)} /> : <>
      <div className={'photo-drop' + (dragging ? ' dragging' : '')}>
        <input hidden ref={picker} type="file" accept={ACCEPTED_FILES} onChange={e => { choose(e.target.files); e.target.value = '' }} />
        {busy ? <div className="scan-status" role="status">
          <div className="scan-sheet" aria-hidden="true"><span className="scan-line" /></div>
          <strong>Распознаём документ…</strong>
        </div> : <>
          <span className="upload-photo-icon" aria-hidden="true" />
          <strong>Перетащите файл сюда</strong><span>или выберите файл на компьютере</span>
          <button onClick={() => picker.current?.click()}><Icon name="folder" />Выбрать файл</button>
          <small>JPG, JPEG, PNG, DOCX, PDF, TXT · до 12 МБ</small>
        </>}
      </div>
      {file && <div className="attached-photo"><Icon name="document" /><div><strong>{file.name}</strong><small>Файл прикреплён</small></div>
        <span className="is-checked" aria-hidden="true">✓</span></div>}
    </>}
    {useText && <small>{text.length.toLocaleString('ru-RU')} из 60 000 символов</small>}
    {error && <p role="alert">{error}</p>}
    <button className="action-primary upload-submit recognize-action" disabled={busy || (textMode ? !text.trim() || text.length > maxTextLength : !file)}
      onClick={() => {
        if (textMode) recognize(new File([text], 'Заявление.txt', { type: 'text/plain' }))
        else if (file) recognize(file)
      }}>
      <span className="recognize-icon" aria-hidden="true" />
      Распознать документ</button>
  </section>
}
