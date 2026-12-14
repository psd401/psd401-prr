// ABOUTME: The box math behind moving and resizing a draft redaction: a moved
// ABOUTME: box keeps its size on the page, a resized one never turns inside out.
import { expect, it } from 'vitest'
import { moveBox, resizeBox } from './redactionCanvas'

const BOX = { x0: 0.2, y0: 0.3, x1: 0.5, y1: 0.4 }

it('moves a box by the drag distance and keeps its size', () => {
  expect(moveBox(BOX, 0.1, -0.1)).toEqual({ x0: 0.3, y0: 0.2, x1: 0.6, y1: 0.3 })
})

it('stops a moved box at the page edge without shrinking it', () => {
  expect(moveBox(BOX, 0.9, 0.9)).toEqual({ x0: 0.7, y0: 0.9, x1: 1, y1: 1 })
  expect(moveBox(BOX, -0.9, -0.9)).toEqual({ x0: 0, y0: 0, x1: 0.3, y1: 0.1 })
})

it('resizes from a corner, leaving the opposite corner in place', () => {
  expect(resizeBox(BOX, 'se', { x: 0.6, y: 0.45 })).toEqual({ x0: 0.2, y0: 0.3, x1: 0.6, y1: 0.45 })
  expect(resizeBox(BOX, 'nw', { x: 0.1, y: 0.25 })).toEqual({ x0: 0.1, y0: 0.25, x1: 0.5, y1: 0.4 })
})

it('resizes from a side along one axis only', () => {
  expect(resizeBox(BOX, 'e', { x: 0.7, y: 0.9 })).toEqual({ x0: 0.2, y0: 0.3, x1: 0.7, y1: 0.4 })
  expect(resizeBox(BOX, 'n', { x: 0.9, y: 0.1 })).toEqual({ x0: 0.2, y0: 0.1, x1: 0.5, y1: 0.4 })
})

it('flips a side dragged past its opposite instead of turning inside out', () => {
  expect(resizeBox(BOX, 'w', { x: 0.6, y: 0 })).toEqual({ x0: 0.5, y0: 0.3, x1: 0.6, y1: 0.4 })
})
