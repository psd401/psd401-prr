// ABOUTME: The Compose window floats over the page without blocking it, moves by
// ABOUTME: its title bar, and closes from its button or Escape.
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { FloatingWindow } from './FloatingWindow'

it('opens without blocking the page and closes from its button or Escape', async () => {
  const onClose = vi.fn()
  const { rerender } = render(
    <>
      <button type="button">Behind</button>
      <FloatingWindow open title="Compose" onClose={onClose}><input aria-label="Subject" /></FloatingWindow>
    </>,
  )
  const dialog = screen.getByRole('dialog', { name: /Compose/ })
  expect(dialog).toHaveAttribute('open')
  expect(screen.getByLabelText('Subject')).toHaveFocus()
  // Non-modal: the page beneath stays usable.
  expect(screen.getByRole('button', { name: 'Behind' })).toBeEnabled()

  await userEvent.setup().click(screen.getByRole('button', { name: 'Close Compose' }))
  fireEvent.keyDown(dialog, { key: 'Escape' })
  fireEvent(dialog, new Event('cancel', { cancelable: true }))
  expect(onClose).toHaveBeenCalledTimes(3)

  rerender(<FloatingWindow open={false} title="Compose" onClose={onClose}>x</FloatingWindow>)
  expect(screen.getByRole('dialog', { hidden: true })).not.toHaveAttribute('open')
})

it('moves when its title bar is dragged', () => {
  render(<FloatingWindow open title="Compose" onClose={() => undefined}>body</FloatingWindow>)
  const dialog = screen.getByRole('dialog')
  const bar = screen.getByTitle('Drag to move')
  bar.setPointerCapture = vi.fn()
  bar.hasPointerCapture = vi.fn(() => true)
  bar.releasePointerCapture = vi.fn()
  dialog.getBoundingClientRect = () => ({ left: 100, top: 72, right: 0, bottom: 0, width: 0, height: 0, x: 100, y: 72, toJSON: () => ({}) })
  fireEvent.pointerDown(bar, { clientX: 110, clientY: 80, pointerId: 1 })
  fireEvent.pointerMove(bar, { clientX: 210, clientY: 180, pointerId: 1 })
  fireEvent.pointerUp(bar, { pointerId: 1 })
  expect(dialog.style.left).toBe('200px')
  expect(dialog.style.top).toBe('172px')
  expect(bar.releasePointerCapture).toHaveBeenCalled()
})
