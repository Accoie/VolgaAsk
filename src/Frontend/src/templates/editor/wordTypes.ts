export type WordSelection = { paragraph: number; start: number; end: number }
export type WordEdit = WordSelection & { text: string; component?: string; deleteParagraph?: boolean }
