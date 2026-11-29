import { useEffect, useRef, useState } from 'react'

export function ExpandableTitle({ title }: { title: string }) {
  const container = useRef<HTMLDivElement>(null)
  const measure = useRef<HTMLSpanElement>(null)
  const [expandable, setExpandable] = useState(false)
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    const element = container.current
    const text = measure.current
    if (!element || !text) return

    const update = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(text).lineHeight)
      setExpandable(text.getBoundingClientRect().height > lineHeight * 2 + 1)
    }
    const observer = new ResizeObserver(update)
    observer.observe(element)
    update()
    return () => observer.disconnect()
  }, [title])

  useEffect(() => setExpanded(false), [title])

  return <div className="expandable-title" ref={container}>
    <strong className={expanded ? 'expandable-title__text is-expanded' : 'expandable-title__text'}>{title}</strong>
    <span className="expandable-title__measure" ref={measure} aria-hidden="true">{title}</span>
    {expandable && <button className="expandable-title__toggle" type="button" aria-expanded={expanded}
      onClick={() => setExpanded(value => !value)}>{expanded ? 'Свернуть' : 'Показать полностью'}</button>}
  </div>
}

export function DocumentListSkeleton() {
  return <div className="document-skeleton-list" role="status" aria-label="Загружаются документы">
    {Array.from({ length: 3 }, (_, index) => <div className="document-skeleton-row" key={index} aria-hidden="true">
      <div className="document-skeleton-content">
        <span className="document-skeleton-line document-skeleton-title" />
        <span className="document-skeleton-line document-skeleton-meta" />
      </div>
      <span className="document-skeleton-line document-skeleton-action" />
    </div>)}
  </div>
}
