// ABOUTME: A movable, non-blocking window for long writing tasks: drag it by its
// ABOUTME: title bar, resize it from the corner, and keep reading the page beneath.
import { useEffect, useId, useRef, useState, type PointerEvent, type ReactNode } from 'react'

/**
 * Unlike ``Modal`` this never blocks the page. The officer writing a letter
 * needs the request beside it, so the window opens as a non-modal
 * ``<dialog>`` (no backdrop, the page still scrolls and can be clicked),
 * and can be dragged anywhere on screen by its title bar. Escape or the
 * close button closes it.
 */
export function FloatingWindow({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const [position, setPosition] = useState<{ x: number; y: number } | null>(null)
  const drag = useRef<{ dx: number; dy: number } | null>(null)

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.show()
      const width = Math.min(720, window.innerWidth - 32)
      setPosition((current) => current ?? { x: Math.max(16, window.innerWidth - width - 24), y: 72 })
      // Start in the first field of the body, not on the close button.
      dialog.querySelector<HTMLElement>('[data-window-body] :is(input, select, textarea, button)')?.focus()
    }
    if (!open && dialog.open) dialog.close()
  }, [open])

  const clamp = (x: number, y: number) => ({
    x: Math.min(Math.max(x, 8 - (ref.current?.offsetWidth ?? 0) + 120), window.innerWidth - 120),
    y: Math.min(Math.max(y, 8), window.innerHeight - 48),
  })

  const startDrag = (event: PointerEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).closest('button')) return
    const rect = ref.current?.getBoundingClientRect()
    if (!rect) return
    drag.current = { dx: event.clientX - rect.left, dy: event.clientY - rect.top }
    event.currentTarget.setPointerCapture?.(event.pointerId)
  }
  const moveDrag = (event: PointerEvent<HTMLDivElement>) => {
    if (!drag.current) return
    setPosition(clamp(event.clientX - drag.current.dx, event.clientY - drag.current.dy))
  }
  const endDrag = (event: PointerEvent<HTMLDivElement>) => {
    drag.current = null
    if (event.currentTarget.hasPointerCapture?.(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
  }

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault()
          onClose()
        }
      }}
      style={position ? { left: position.x, top: position.y } : undefined}
      className="nx-modal fixed z-50 m-0 flex max-h-[85vh] w-[min(45rem,calc(100vw-2rem))] resize flex-col gap-0 overflow-hidden p-0 shadow-2xl [&:not([open])]:hidden"
    >
      <div
        className="flex cursor-move touch-none select-none items-center justify-between gap-3 border-b border-line bg-surface-sunken px-5 py-3"
        onPointerDown={startDrag}
        onPointerMove={moveDrag}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        title="Drag to move"
      >
        <h2 id={titleId} className="text-xl">
          <span aria-hidden="true" className="mr-2 text-ink-muted">⠿</span>
          {title}
        </h2>
        <button
          type="button"
          aria-label={`Close ${title}`}
          onClick={onClose}
          className="rounded-md px-2 py-1 text-lg text-ink-muted hover:bg-surface-raised hover:text-ink"
        >
          ×
        </button>
      </div>
      <div data-window-body className="min-h-0 flex-1 overflow-y-auto p-6">{children}</div>
    </dialog>
  )
}
