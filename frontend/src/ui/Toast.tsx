// ABOUTME: Minimal toast system — success/error notices in the corner, auto-
// ABOUTME: dismissing, so no action outcome is silent.
import {
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from 'react'

import { ToastContext, type ToastTone } from './toastContext'

interface ToastMessage {
  id: number
  tone: ToastTone
  text: string
}

const TOAST_LIFETIME_MS = 5000

let nextId = 1

// Each toast owns its dismissal timer, so the timer is cleared with the toast
// and none can fire after the provider is gone.
function Toast({
  toast,
  onDismiss,
}: {
  toast: ToastMessage
  onDismiss: (id: number) => void
}) {
  const { id, tone, text } = toast

  useEffect(() => {
    const timer = setTimeout(() => onDismiss(id), TOAST_LIFETIME_MS)
    return () => clearTimeout(timer)
  }, [id, onDismiss])

  return (
    <div
      role="status"
      // An error toast keeps the danger palette rather than Nexus's
      // inverse toast, so a failure never reads like a confirmation.
      className={`nx-toast pointer-events-auto min-w-0 ${
        tone === 'success'
          ? ''
          : 'border border-danger bg-danger-soft text-danger-ink'
      }`}
    >
      <span aria-hidden="true">{tone === 'success' ? '✓' : '!'}</span>
      {text}
    </div>
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastMessage[]>([])

  const push = useCallback((tone: ToastTone, text: string) => {
    const id = nextId++
    setToasts((t) => [...t, { id, tone, text }])
  }, [])

  const dismiss = useCallback((id: number) => {
    setToasts((t) => t.filter((m) => m.id !== id))
  }, [])

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex max-w-[calc(100vw-2rem)] flex-col items-end gap-2">
        {toasts.map((t) => (
          <Toast key={t.id} toast={t} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}
