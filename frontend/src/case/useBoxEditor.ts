// ABOUTME: Pointer handling for a page preview: drag on the page to draw a
// ABOUTME: draft box, drag the box to move it, drag a handle to resize it.
import { useCallback, useState, type PointerEvent as ReactPointerEvent } from 'react'
import {
  moveBox,
  normalizedBox,
  pointerPosition,
  resizeBox,
  tooSmall,
  type BoxHandle,
  type NormalizedBox,
} from './redactionCanvas'

interface Drag {
  handle: BoxHandle | 'draw'
  origin: { x: number; y: number }
  box: NormalizedBox
}

function grabbed(event: ReactPointerEvent<HTMLElement>): BoxHandle | null {
  const target = event.target instanceof Element ? event.target.closest('[data-box-handle]') : null
  return (target?.getAttribute('data-box-handle') as BoxHandle | null) ?? null
}

function dragged(drag: Drag, point: { x: number; y: number }): NormalizedBox {
  if (drag.handle === 'draw') return normalizedBox(drag.origin, point)
  if (drag.handle === 'move') return moveBox(drag.box, point.x - drag.origin.x, point.y - drag.origin.y)
  // The grabbed edge follows the pointer's travel, not its position, so taking
  // hold of a handle a few pixels off the edge never makes the box jump.
  const { box, handle, origin } = drag
  const clamp = (value: number) => Math.max(0, Math.min(1, value))
  return resizeBox(box, handle, {
    x: clamp((handle.includes('w') ? box.x0 : box.x1) + point.x - origin.x),
    y: clamp((handle.includes('n') ? box.y0 : box.y1) + point.y - origin.y),
  })
}

export function useBoxEditor({
  draftBox,
  setDraftBox,
  enabled = true,
  onDraw,
  onTooSmall,
}: {
  draftBox: NormalizedBox | null
  setDraftBox: (box: NormalizedBox | null) => void
  enabled?: boolean
  /** Called when a new box is started (not when the draft is moved or resized). */
  onDraw?: () => void
  /** Called when a newly drawn box was too small to keep. */
  onTooSmall?: () => void
}) {
  const [drag, setDrag] = useState<Drag | null>(null)
  const stopDragging = useCallback(() => setDrag(null), [])

  function onPointerDown(event: ReactPointerEvent<HTMLElement>) {
    if (!enabled) return
    // Captured so a release outside the page still ends the drag here.
    event.currentTarget.setPointerCapture?.(event.pointerId)
    const point = pointerPosition(event)
    const handle = grabbed(event)
    if (handle && draftBox) {
      setDrag({ handle, origin: point, box: draftBox })
      return
    }
    onDraw?.()
    const box = normalizedBox(point, point)
    setDrag({ handle: 'draw', origin: point, box })
    setDraftBox(box)
  }

  function onPointerMove(event: ReactPointerEvent<HTMLElement>) {
    if (!drag) return
    if (event.buttons === 0) {
      // The button came up somewhere the page never heard about.
      setDrag(null)
      return
    }
    setDraftBox(dragged(drag, pointerPosition(event)))
  }

  function onPointerUp(event: ReactPointerEvent<HTMLElement>) {
    if (!drag) return
    const box = dragged(drag, pointerPosition(event))
    setDrag(null)
    if (!tooSmall(box)) {
      setDraftBox(box)
    } else if (drag.handle === 'draw') {
      setDraftBox(null)
      onTooSmall?.()
    } else {
      // A resize squeezed to nothing keeps the box it started with.
      setDraftBox(drag.box)
    }
  }

  function onPointerCancel() {
    if (!drag) return
    setDraftBox(drag.handle === 'draw' ? null : drag.box)
    setDrag(null)
  }

  return {
    /** Whether the page accepts drawing; a draft is movable only then. */
    enabled,
    dragging: drag !== null,
    stopDragging,
    handlers: { onPointerDown, onPointerMove, onPointerUp, onPointerCancel },
  }
}
