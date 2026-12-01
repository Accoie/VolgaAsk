import emblem from './assets/volga-tech-seal.png'

export function Brand({ showEmblem = false }: { showEmblem?: boolean }) {
  return <span className="brand">
    {showEmblem && <img className="brand-emblem" src={emblem} alt="" />}
    <span>Volga<b>Ask</b></span>
  </span>
}
