const paths = {
  person: 'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
  study: 'M2 9l10-5 10 5-10 5zM6 11v6q6 5 12 0v-6M22 9v8',
  mail: 'M3 5h18v14H3z M3 6l9 7 9-7',
  settings:
    'M2 5h12m5 0h3M2 12h3m5 0h12M2 19h12m5 0h3M19 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M10 12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M19 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  next: 'M9 5l7 7-7 7',
  expand: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  refresh: 'M20 5v6h-6M4 19v-6h6M20 11a8 8 0 0 0-14-4M4 13a8 8 0 0 0 14 4',
  preview: 'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  check: 'M4 12l5 5L20 6',
  shield: 'M12 2 4 5v6q0 7 8 11 8-4 8-11V5ZM8.5 12l2.5 2.5 5-5',
  edit: 'M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4',
  menu: 'M3 5h18M3 12h18M3 19h18',
  close: 'M6 6l12 12M6 18 18 6',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  users: 'M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M3 21a8 7 0 0 1 16 0M18 5q6 4 0 7m1 3q3 1 3 6',
  search: 'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
  panel: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M9 4v16',
  plus: 'M12 5v14M5 12h14',
  chat: 'M7 18l-4 3V7q0-3 3-3h12q3 0 3 3v8q0 3-3 3H7M8 9h8M8 13h5',
  scan: 'M3 8V5q0-2 2-2h3M16 3h3q2 0 2 2v3M3 16v3q0 2 2 2h3M16 21h3q2 0 2-2v-3M5 12h14M8 8h8M8 16h6',
  folder: 'M3 7q0-2 2-2h5l2 3h7q2 0 2 2v7q0 2-2 2H5q-2 0-2-2ZM3 10h18',
  logout: 'M10 4H5v16h5M9 12h12m-5-5 5 5-5 5',
  moon: 'M20 14A9 9 0 0 1 10 4a8.6 8.6 0 1 0 10 10Z',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  auto: 'M10 4Q11 12 18 13Q11 14 10 22Q9 14 2 13Q9 12 10 4ZM19 2v6m-3-3h6',
  help: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3 3 0 1 1 5 2q-2 1-2 3M12 17v.2',
  doc: 'M5 3h9l5 5v13H5ZM14 3v6h5M9 13h6m-6 4h4',
  arrow: 'M6 18 18 6M7 6h11v11',
}

export function WorkspaceIcon({ name }: { name: keyof typeof paths }) {
  return (
    <svg className="workspace-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  )
}
