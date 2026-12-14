// ABOUTME: One redaction box drawn over a page preview: saved (black), the
// ABOUTME: person's draft (amber, movable and resizable), or an AI suggestion (blue).
import type { BoxHandle, NormalizedBox } from './redactionCanvas'

const HANDLES: { handle: Exclude<BoxHandle, 'move'>; label: string; place: string; cursor: string }[] = [
  { handle: 'nw', label: 'top left', place: '-left-2 -top-2', cursor: 'cursor-nwse-resize' },
  { handle: 'n', label: 'top', place: 'left-1/2 -top-2 -translate-x-1/2', cursor: 'cursor-ns-resize' },
  { handle: 'ne', label: 'top right', place: '-right-2 -top-2', cursor: 'cursor-nesw-resize' },
  { handle: 'e', label: 'right', place: '-right-2 top-1/2 -translate-y-1/2', cursor: 'cursor-ew-resize' },
  { handle: 'se', label: 'bottom right', place: '-bottom-2 -right-2', cursor: 'cursor-nwse-resize' },
  { handle: 's', label: 'bottom', place: '-bottom-2 left-1/2 -translate-x-1/2', cursor: 'cursor-ns-resize' },
  { handle: 'sw', label: 'bottom left', place: '-bottom-2 -left-2', cursor: 'cursor-nesw-resize' },
  { handle: 'w', label: 'left', place: '-left-2 top-1/2 -translate-y-1/2', cursor: 'cursor-ew-resize' },
]

export function Region({
  box,
  draft = false,
  proposal = false,
  editable = false,
}: {
  box: NormalizedBox
  draft?: boolean
  proposal?: boolean
  /** A draft the person can drag to move, or stretch by its handles. */
  editable?: boolean
}) {
  return (
    <span
      aria-hidden="true"
      aria-label={editable ? 'Move redaction box' : undefined}
      title={editable ? 'Drag to move · drag a corner to resize' : undefined}
      data-box-handle={editable ? 'move' : undefined}
      className={`absolute border-2 ${editable ? 'cursor-move' : 'pointer-events-none'} ${
        draft
          ? 'border-warning bg-warning/40'
          : proposal
            ? 'border-info bg-info/30'
            : 'border-danger bg-black/70'
      }`}
      style={{
        left: `${box.x0 * 100}%`,
        top: `${box.y0 * 100}%`,
        width: `${(box.x1 - box.x0) * 100}%`,
        height: `${(box.y1 - box.y0) * 100}%`,
      }}
    >
      {editable && HANDLES.map(({ handle, label, place, cursor }) => (
        <span
          key={handle}
          aria-label={`Resize redaction box from ${label}`}
          data-box-handle={handle}
          className={`absolute h-3 w-3 rounded-sm border-2 border-warning bg-surface-raised ${place} ${cursor}`}
        />
      ))}
    </span>
  )
}
