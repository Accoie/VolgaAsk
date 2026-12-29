import { useCallback, useMemo, useState } from 'react'
import { formatFieldValue, type PendingApplication, type FieldExtraction, type OcrTextBlock } from './recognitionTypes'

export function SourceDocument({
  application,
  draft,
  focused,
}: {
  application: PendingApplication
  draft: FieldExtraction | null
  focused: string
}) {
  const lines = useMemo(() => indexTranscript(application.blocks), [application.blocks])
  const markers = useMemo(() => buildFieldMarkers(lines, draft, focused), [lines, draft, focused])
  if (application.blocks.some((block) => block.corners.length) || !application.blocks.length) {
    return <SourcePhoto file={application.file} markers={markers} />
  }
  return (
    <figure className="source-sheet">
      <figcaption>{application.file.name}</figcaption>
      <div className="source-text">
        {application.blocks.map((block, index) => {
          const marker = markers.get(block)
          const state = marker?.missing ? 'missing' : 'matched'
          return (
            <div key={index} className={marker ? state + (marker.focused ? ' focused' : '') : ''}>
              {block.text}
            </div>
          )
        })}
      </div>
    </figure>
  )
}

function SourcePhoto({ file, markers }: { file: File; markers: ReturnType<typeof buildFieldMarkers> }) {
  const [size, setSize] = useState({ width: 0, height: 0 })
  const attachPhoto = useCallback((image: HTMLImageElement | null) => {
    if (!image) return
    const source = URL.createObjectURL(file)
    image.src = source
    return () => URL.revokeObjectURL(source)
  }, [file])
  return (
    <figure className="source-sheet">
      <div>
          <img
            ref={attachPhoto}
            alt={file.name}
            onLoad={(event) => {
              setSize({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })
            }}
          />
        {size.width > 0 && (
          <svg aria-hidden="true" viewBox={`0 0 ${size.width} ${size.height}`}>
            {[...markers].map(([block, marker], markerIndex) => (
              <polygon
                key={markerIndex}
                className={(marker.missing ? 'missing' : 'matched') + (marker.focused ? ' focused' : '')}
                points={block.corners.map(([x, y]) => x + ',' + y).join(' ')}
              />
            ))}
          </svg>
        )}
      </div>
    </figure>
  )
}

function indexTranscript(blocks: OcrTextBlock[]) {
  let transcript = ''
  const lines = blocks.map((block) => {
    if (transcript) transcript += ' '
    const start = transcript.length
    transcript += normalizeOcrText(block.text)
    return { block, start, end: transcript.length }
  })

  return { lines, transcript }
}

function buildFieldMarkers(
  { lines, transcript }: ReturnType<typeof indexTranscript>,
  draft: FieldExtraction | null,
  focused: string
) {
  const markers = new Map<OcrTextBlock, { missing: boolean; focused: boolean }>()
  if (!draft) return markers
  for (const field of draft.fields) {
    const { missing, matches } = locateField(field, draft, { lines, transcript })
    for (const { block } of matches) {
      const previous = markers.get(block)
      markers.set(block, {
        missing: missing && (previous?.missing ?? true),
        focused: field.key === focused || previous?.focused === true,
      })
    }
  }
  return markers
}

function findMatchingLines(
  needle: string,
  transcript: string,
  lines: { block: OcrTextBlock; start: number; end: number }[]
) {
  const literal = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])${literal}(?![\\p{L}\\p{N}])`, 'gu')
  const match = pattern.exec(transcript)
  if (!match || pattern.test(transcript)) return []
  return lines.filter((line) => line.end > match.index && line.start < match.index + needle.length)
}

function normalizeOcrText(text: string) {
  return text.toLocaleLowerCase('ru').trim().replace(/\s+/g, ' ')
}

function isMissingValue(field: FieldExtraction['fields'][number], value: FieldExtraction['values'][string] | undefined) {
  return field.required && (value == null || value === '')
}

function locateField(
  field: FieldExtraction['fields'][number],
  draft: FieldExtraction,
  { lines, transcript }: ReturnType<typeof indexTranscript>
) {
  const value = draft.values[field.key]
  const missing = isMissingValue(field, value)
  const needle = normalizeOcrText(missing ? field.label || field.key : formatFieldValue(value ?? null))
  if (!needle) return { missing, matches: [] }
  const sourceLines = missing ? undefined : draft.source_lines?.[field.key]
  const matches = sourceLines?.length
    ? sourceLines.map((index) => lines[index]).filter((line) => line !== undefined)
    : findMatchingLines(needle, transcript, lines)
  return { missing, matches }
}
