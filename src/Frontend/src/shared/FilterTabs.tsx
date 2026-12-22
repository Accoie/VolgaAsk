import './FilterTabs.css'

type FilterTabsProps<T extends string> = {
  label: string
  items: readonly { key: T; label: string; count?: number }[]
  selected: T
  disabled?: boolean
  onChange: (value: T) => void
}

export function FilterTabs<T extends string>({ label, items, selected, disabled, onChange }: FilterTabsProps<T>) {
  return (
    <div className="library-tabs" role="group" aria-label={label}>
      {items.map((item) => (
        <button
          type="button"
          key={item.key}
          disabled={disabled}
          aria-pressed={item.key === selected}
          onClick={() => onChange(item.key)}
        >
          {item.label}
          <span>{item.count}</span>
        </button>
      ))}
    </div>
  )
}
