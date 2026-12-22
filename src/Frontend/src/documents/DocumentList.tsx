import { useEffect, useRef, useState, type ReactNode } from 'react'

export function DocumentRow({
  title,
  href,
  onOpen,
  disabled,
  details,
  titleActions,
  actions,
}: {
  title: string
  href?: string
  onOpen?: () => void
  disabled?: boolean
  details: ReactNode
  titleActions?: ReactNode
  actions?: ReactNode
}) {
  const clickable = Boolean(href || (onOpen && !disabled))
  return (
    <div
      className={clickable ? 'row document-list-row document-list-row--open' : 'row document-list-row'}
      onClick={
        clickable
          ? (event) => {
              if ((event.target as Element).closest('button, a') || window.getSelection()?.isCollapsed === false) return
              if (href) window.open(href, '_blank', 'noopener,noreferrer')
              else onOpen?.()
            }
          : undefined
      }
    >
      <span className="file-mark" aria-hidden="true">
        PDF
      </span>
      <div className="document-list-content">
        <div className="document-list-heading">
          <ExpandableTitle title={title} href={href} onActivate={onOpen} disabled={disabled} />
          {titleActions && <div className="document-title-actions">{titleActions}</div>}
        </div>
        {details}
        {actions && <div className="actions">{actions}</div>}
      </div>
    </div>
  )
}

export function DocumentAction({
  icon,
  label,
  href,
  onClick,
  disabled,
}: {
  icon: 'edit' | 'download' | 'delete' | 'preview'
  label: string
  href?: string
  onClick?: () => void
  disabled?: boolean
}) {
  const props = { className: 'document-icon-action document-icon-action--' + icon, title: label, 'aria-label': label }
  const image =
    icon === 'preview' ? (
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z" />
        <circle cx="12" cy="12" r="3" />
      </svg>
    ) : (
      <span aria-hidden="true" />
    )
  return href ? (
    <a {...props} href={href} target="_blank" rel="noreferrer" download={icon === 'download'}>
      {image}
    </a>
  ) : (
    <button {...props} type="button" disabled={disabled} onClick={onClick}>
      {image}
    </button>
  )
}

type ExpandableTitleProps = {
  title: string
  href?: string
  onActivate?: () => void
  disabled?: boolean
}
export function ExpandableTitle(props: ExpandableTitleProps) {
  const { title } = props
  const container = useRef<HTMLDivElement>(null)
  const measure = useRef<HTMLSpanElement>(null)
  const [expandable, setExpandable] = useState(false)
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    const element = container.current
    const text = measure.current
    if (!element || !text) return

    const updateTitleOverflow = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(text).lineHeight)
      setExpandable(text.getBoundingClientRect().height > lineHeight * 2 + 1)
    }
    const observer = new ResizeObserver(updateTitleOverflow)
    observer.observe(element)
    updateTitleOverflow()
    return () => observer.disconnect()
  }, [title])

  useEffect(() => setExpanded(false), [title])

  const titleClass = expanded ? 'expandable-title__text is-expanded' : 'expandable-title__text'

  return (
    <div className="expandable-title" ref={container}>
      <TitleAction {...props} className={titleClass} />
      <span className="expandable-title__measure" ref={measure} aria-hidden="true">
        {title}
      </span>
      {expandable && (
        <button
          className="expandable-title__toggle"
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? 'Свернуть' : 'Показать полностью'}
        </button>
      )}
    </div>
  )
}

export function DocumentListSkeleton() {
  return (
    <div className="document-skeleton-list" role="status" aria-label="Загружаются документы">
      {Array.from({ length: 3 }, (_, index) => (
        <div className="document-skeleton-row" key={index} aria-hidden="true">
          <div className="document-skeleton-content">
            <span className="document-skeleton-line document-skeleton-title" />
            <span className="document-skeleton-line document-skeleton-meta" />
          </div>
          <span className="document-skeleton-line document-skeleton-action" />
        </div>
      ))}
    </div>
  )
}

function TitleAction({ title, href, onActivate, disabled, className }: ExpandableTitleProps & { className: string }) {
  if (href)
    return (
      <a className={className} href={href} target="_blank" rel="noreferrer">
        {title}
      </a>
    )
  if (onActivate)
    return (
      <button type="button" className={className + ' expandable-title__open'} disabled={disabled} onClick={onActivate}>
        {title}
      </button>
    )
  return <strong className={className}>{title}</strong>
}
