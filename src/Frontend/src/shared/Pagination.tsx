type PaginationProps = {
  label: string
  page: number
  pageCount: number
  disabled?: boolean
  onChange: (page: number) => void
}

export function Pagination({ label, page, pageCount, disabled, onChange }: PaginationProps) {
  if (pageCount <= 1) return null
  return (
    <nav className="account-pages" aria-label={label}>
      <button disabled={disabled || page <= 1} onClick={() => onChange(page - 1)}>
        Назад
      </button>
      <span aria-live="polite">
        {page} из {pageCount}
      </span>
      <button disabled={disabled || page >= pageCount} onClick={() => onChange(page + 1)}>
        Далее
      </button>
    </nav>
  )
}
