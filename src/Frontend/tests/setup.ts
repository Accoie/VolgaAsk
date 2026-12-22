import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// jsdom пока не реализует открытие нативного <dialog>.
HTMLDialogElement.prototype.showModal ??= function () {
  this.open = true
}

afterEach(() => {
  cleanup()
  sessionStorage.clear()
  vi.useRealTimers()
})
