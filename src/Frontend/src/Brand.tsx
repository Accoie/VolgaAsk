export function Brand({ showEmblem = false }: { showEmblem?: boolean }) {
  return <span className="brand">
    {showEmblem && <span className="brand-emblem" aria-hidden="true" />}
    <span>Волга<b>Ум</b></span>
  </span>
}
