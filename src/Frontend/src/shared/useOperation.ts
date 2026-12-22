import { useState, useRef } from 'react'
import { errorMessage } from './http/errors'

export function useOperation() {
  const operationInProgressRef = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function execute(operation: () => Promise<void>) {
    if (operationInProgressRef.current) return
    operationInProgressRef.current = true
    setBusy(true)
    setError('')
    try {
      await operation()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      operationInProgressRef.current = false
      setBusy(false)
    }
  }
  return { execute, busy, error, setError }
}
