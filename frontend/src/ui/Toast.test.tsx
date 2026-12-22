// ABOUTME: Toast lifetime contracts — each notice dismisses itself, and no
// ABOUTME: dismissal timer outlives the provider that showed the notice.
import { act, render, screen } from '@testing-library/react'
import { useContext } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { ToastProvider } from './Toast'
import { ToastContext, type ToastTone } from './toastContext'

let push: (tone: ToastTone, text: string) => void

function Capture() {
  push = useContext(ToastContext)
  return null
}

function renderProvider() {
  return render(
    <ToastProvider>
      <Capture />
    </ToastProvider>,
  )
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

it('dismisses each toast five seconds after it appeared', () => {
  renderProvider()
  act(() => push('success', 'Saved'))
  act(() => vi.advanceTimersByTime(3000))
  act(() => push('error', 'Failed'))

  act(() => vi.advanceTimersByTime(1999))
  expect(screen.getByText('Saved')).toBeInTheDocument()

  act(() => vi.advanceTimersByTime(1))
  expect(screen.queryByText('Saved')).not.toBeInTheDocument()
  expect(screen.getByText('Failed')).toBeInTheDocument()

  act(() => vi.advanceTimersByTime(3000))
  expect(screen.queryByText('Failed')).not.toBeInTheDocument()
})

it('leaves no timer running after the provider unmounts', () => {
  const { unmount } = renderProvider()
  act(() => push('success', 'Saved'))

  unmount()

  expect(vi.getTimerCount()).toBe(0)
})

it('starts no timer for a toast pushed after the provider unmounted', () => {
  const { unmount } = renderProvider()
  unmount()

  push('success', 'Saved')

  expect(vi.getTimerCount()).toBe(0)
})
