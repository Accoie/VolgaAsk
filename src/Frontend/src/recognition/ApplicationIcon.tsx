export function ApplicationIcon({ name }: { name: 'folder' | 'document' | 'search' | 'delete' }) {
  const paths = {
    folder: 'M3 19V6h6l2 2h9v3 M3 19l3-8h16l-3 8z',
    document: 'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6',
    search: 'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
    delete: 'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
  }
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  )
}
