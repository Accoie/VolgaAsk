import { useRef, useState } from 'react'
import { ApplicationIcon as Icon } from './ApplicationIcon'

import { ACCEPTED_FILES } from './documentUploadPolicy'

const maxTextLength = 60_000

type DocumentUploadProps = {
  file?: File
  busy: boolean
  dragging: boolean
  error: string
  onSelectFile: (files: FileList | null) => void
  onRecognize: (file: File) => void
}
export function DocumentUpload({ file, busy, dragging, error, onSelectFile, onRecognize }: DocumentUploadProps) {
  const [textForFile, setTextForFile] = useState<File | null>()
  const textMode = textForFile === (file ?? null)
  const [text, setText] = useState('')
  const useText = textMode && !busy
  return (
    <section className="application-panel upload-panel">
      <h1>Новое заявление</h1>
      <div className="management-tabs">
        <button disabled={busy} aria-pressed={!textMode} onClick={() => setTextForFile(undefined)}>
          Файл или фото
        </button>
        <button disabled={busy} aria-pressed={textMode} onClick={() => setTextForFile(file ?? null)}>
          Вставить текст
        </button>
      </div>
      {useText ? (
        <textarea
          aria-label="Текст заявления"
          placeholder="Вставьте текст заявления…"
          rows={12}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      ) : (
        <DocumentFilePicker {...{ file, busy, dragging, onSelectFile }} />
      )}
      {useText && (
        <small>
          {text.length.toLocaleString('ru-RU')} из {maxTextLength.toLocaleString('ru-RU')} символов
        </small>
      )}
      {error && <p role="alert">{error}</p>}
      <button
        className="action-primary upload-submit recognize-action"
        disabled={busy || (textMode ? !text.trim() || text.length > maxTextLength : !file)}
        onClick={() => {
          if (textMode) onRecognize(new File([text], 'Заявление.txt', { type: 'text/plain' }))
          else if (file) onRecognize(file)
        }}
      >
        <span className="recognize-icon" aria-hidden="true" />
        Распознать документ
      </button>
    </section>
  )
}

function DocumentFilePicker({
  file,
  busy,
  dragging,
  onSelectFile,
}: Pick<DocumentUploadProps, 'file' | 'busy' | 'dragging' | 'onSelectFile'>) {
  const picker = useRef<HTMLInputElement>(null)
  return (
    <>
      <div className={'photo-drop' + (dragging ? ' dragging' : '')}>
        <input
          hidden
          ref={picker}
          type="file"
          accept={ACCEPTED_FILES}
          onChange={(event) => {
            onSelectFile(event.target.files)
            event.target.value = ''
          }}
        />
        {busy ? (
          <ScanStatus />
        ) : (
          <>
            <span className="upload-photo-icon" aria-hidden="true" />
            <strong>Перетащите файл сюда</strong>
            <span>или выберите файл на компьютере</span>
            <button onClick={() => picker.current?.click()}>
              <Icon name="folder" />
              Выбрать файл
            </button>
            <small>JPG, JPEG, PNG, DOCX, PDF, TXT · до 12 МБ</small>
          </>
        )}
      </div>
      {file && (
        <div className="attached-photo">
          <Icon name="document" />
          <div>
            <strong>{file.name}</strong>
            <small>Файл прикреплён</small>
          </div>
          <span className="is-checked" aria-hidden="true">
            ✓
          </span>
        </div>
      )}
    </>
  )
}
function ScanStatus() {
  return (
    <div className="scan-status" role="status">
      <div className="scan-sheet" aria-hidden="true">
        <span className="scan-line" />
      </div>
      <strong>Распознаём документ…</strong>
    </div>
  )
}
