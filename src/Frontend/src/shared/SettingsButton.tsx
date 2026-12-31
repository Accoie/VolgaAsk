import { useEffect, useId, useRef, type ReactNode } from 'react'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'

export function SettingsButton({ children }: { children: ReactNode }) {
  const popoverId = useId()
  const popover = useRef<HTMLElement>(null)

  useEffect(() => {
    const menu = popover.current
    function dismiss() {
      if (menu?.matches(':popover-open')) menu.hidePopover()
    }
    window.addEventListener('scroll', dismiss, true)
    window.addEventListener('resize', dismiss)
    return () => {
      window.removeEventListener('scroll', dismiss, true)
      window.removeEventListener('resize', dismiss)
    }
  }, [])

  function positionMenu(button: HTMLButtonElement) {
    const menu = popover.current
    if (!menu) return
    const bounds = button.getBoundingClientRect()
    menu.style.setProperty('--button-right', bounds.right + 'px')
    menu.style.setProperty('--button-bottom', bounds.bottom + 'px')
    menu.style.setProperty('--button-top', bounds.top + 'px')
  }

  return (
    <>
      <button
        type="button"
        className="settings-button"
        aria-label="Настройки"
        title="Настройки"
        popoverTarget={popoverId}
        onClick={(event) => positionMenu(event.currentTarget)}
      >
        <Icon name="settings" />
      </button>
      <section ref={popover} className="settings-popover" id={popoverId} popover="auto" aria-label="Настройки">
        {children}
      </section>
    </>
  )
}
