import { useEffect, useRef, type MouseEvent, type PointerEvent } from 'react'

const holdDurationMs = 550
const movementTolerancePx = 10

export function useChatPress(open: () => void, requestDeletion?: () => void) {
  const press = useRef<{ x: number; y: number; timer: number } | null>(null)
  const held = useRef(false)

  function cancel() {
    if (press.current) window.clearTimeout(press.current.timer)
    press.current = null
  }

  const canDelete = Boolean(requestDeletion)
  useEffect(() => cancel, [canDelete])

  function start(event: PointerEvent<HTMLButtonElement>) {
    cancel()
    held.current = false
    if (!requestDeletion || event.pointerType !== 'touch' || !event.isPrimary) return
    const timer = window.setTimeout(() => {
      held.current = true
      requestDeletion()
    }, holdDurationMs)
    press.current = { x: event.clientX, y: event.clientY, timer }
  }

  function move(event: PointerEvent<HTMLButtonElement>) {
    const origin = press.current
    if (!origin) return
    const distance = Math.hypot(event.clientX - origin.x, event.clientY - origin.y)
    if (distance > movementTolerancePx) cancel()
  }

  return {
    onPointerDown: start,
    onPointerMove: move,
    onPointerCancel: cancel,
    onPointerUp: cancel,
    onPointerLeave: cancel,
    onContextMenu(event: MouseEvent) {
      if (press.current || held.current) event.preventDefault()
    },
    onClick(event: MouseEvent) {
      if (!held.current || event.detail === 0) open()
      held.current = false
    },
  }
}
