import { useEffect, useRef, useState, type DragEvent } from 'react'
import { readUpload, INVALID_UPLOAD } from './documentUploadPolicy'
import { recognizeFile } from './recognitionApi'
import { errorMessage } from '../shared/http/errors'
import type { Recognition, Screen } from './recognitionTypes'
type UploadActions = {
  deleting: boolean
  reviewDocument: (file: File, result: Recognition) => void
  setScreen: (screen: Screen) => void
  setError: (message: string) => void
}

export function useRecognitionUpload({ deleting, reviewDocument, setScreen, setError }: UploadActions) {
  const [file, setFile] = useState<File>()
  const [recognizing, setRecognizing] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const recognition = useRef<AbortController | null>(null)
  useEffect(() => () => recognition.current?.abort(), [])

  function resetUpload() {
    recognition.current?.abort()
    recognition.current = null
    setRecognizing(false)
    setFile(undefined)
    setUploadError('')
  }

  function chooseDocument(files: FileList | null, startImmediately = false) {
    if (recognition.current || deleting || !files?.length) return
    const source = readUpload(files)
    setError('')
    setScreen('upload')
    setUploadError(source ? '' : INVALID_UPLOAD)
    setFile(source)
    if (source && startImmediately) void recognizeDocument(source)
  }

  async function recognizeDocument(file: File) {
    if (recognition.current) return
    const controller = new AbortController()
    recognition.current = controller
    setRecognizing(true)
    setUploadError('')
    try {
      const result = await recognizeFile(file, controller.signal)
      if (!controller.signal.aborted) reviewDocument(file, result)
    } catch (e) {
      if (!controller.signal.aborted) setUploadError(errorMessage(e))
    } finally {
      if (recognition.current === controller) {
        recognition.current = null
        setRecognizing(false)
      }
    }
  }
  return { file, recognizing, uploadError, chooseDocument, recognizeDocument, resetUpload }
}

export function useDocumentDrop(
  screen: Screen,
  disabled: boolean,
  chooseDocument: ReturnType<typeof useRecognitionUpload>['chooseDocument']
) {
  const [dragging, setDragging] = useState(false)
  const canDrop = (screen === 'list' || screen === 'upload') && !disabled
  function leaveDocument(event: DragEvent<HTMLElement>) {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
  }
  function dragDocument(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    event.dataTransfer.dropEffect = canDrop ? 'copy' : 'none'
    setDragging(canDrop)
  }

  function dropDocument(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    setDragging(false)
    if (!canDrop) return
    chooseDocument(event.dataTransfer.files, true)
  }
  return { dragging, handlers: { onDragOver: dragDocument, onDragLeave: leaveDocument, onDrop: dropDocument } }
}
