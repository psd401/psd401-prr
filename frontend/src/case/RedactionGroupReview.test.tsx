// ABOUTME: Reviewing a proposal group: every proposal is listed on its page, and the
// ABOUTME: selected ones are accepted or dismissed together, with leftovers explained.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { RedactionGroupReview } from './RedactionGroupReview'

afterEach(() => vi.unstubAllGlobals())

const proposal = (n: number) => ({
  id: `p${n}`, record_item: `r${n}`, original_filename: `mail-${n}.pdf`, page_number: 1,
  x0: 0.1, y0: 0.2, x1: 0.4, y1: 0.22, confidence: 0.9, rationale: `Student number ${n}.`,
})

interface Post { request: string; proposal_ids: string[]; accept: boolean; reason?: string; explanation?: string }

/** A small stand-in server: decided proposals leave the list; `stuck` ones cannot be decided. */
function serve(count: number, { stuck = [] as string[], failAfter = Infinity } = {}) {
  let left = Array.from({ length: count }, (_, i) => proposal(i + 1))
  const posts: Post[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    let body: unknown
    if (init?.method === 'POST') {
      if (posts.length >= failAfter) {
        return { ok: false, status: 503, text: async () => '{"detail":"Storage is down."}' } as Response
      }
      const post = JSON.parse(String(init.body)) as Post
      posts.push(post)
      const done = post.proposal_ids.filter((id) => !stuck.includes(id))
      left = left.filter((row) => !done.includes(row.id))
      body = {
        decided: done.length,
        not_decided: post.proposal_ids.filter((id) => stuck.includes(id))
          .map((id) => ({ id, detail: 'The record changed.' })),
      }
    } else {
      const limit = Number(new URL(String(input), 'http://x').searchParams.get('limit'))
      body = {
        exemption_citation: 'FERPA', pattern_label: 'Student identifier',
        total: left.length, proposals: left.slice(0, limit),
      }
    }
    return { ok: true, status: 200, text: async () => JSON.stringify(body) } as Response
  }))
  return posts
}

function setup() {
  const onClose = vi.fn()
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RedactionGroupReview request="PRR-1" exemptionId={4} pattern="student_identifier" onClose={onClose} />
    </QueryClientProvider>,
  )
  return onClose
}

const rows = () => within(screen.getByRole('list', { name: 'Proposals in this group' })).getAllByRole('listitem')

/** jsdom draws no images: stand in for the reviewer scrolling every page into view. */
const showPages = () => screen.getAllByRole('img').forEach((image) => fireEvent.load(image))

it('shows every proposal on its page and accepts only the selected ones', async () => {
  const posts = serve(3)
  setup()
  expect(await screen.findByText('Student identifier: FERPA')).toBeInTheDocument()
  expect(rows()).toHaveLength(3)
  expect(screen.getByAltText(/mail-1.pdf, around the proposed/)).toHaveAttribute(
    'src', '/api/staff/record-items/r1/preview-page/?page=1',
  )
  expect(screen.getAllByRole('link', { name: 'Open record in a new tab' })[0])
    .toHaveAttribute('href', '/requests/PRR-1/redact?item=r1')
  showPages()
  // Nothing is chosen for the reviewer.
  expect(screen.getByRole('button', { name: 'Accept selected' })).toBeDisabled()

  await userEvent.click(screen.getByLabelText(/Select mail-1.pdf/))
  await userEvent.click(screen.getByLabelText(/Select mail-3.pdf/))
  await userEvent.type(screen.getByLabelText(/Note for all of them/), 'Student record.')
  await userEvent.click(screen.getByRole('button', { name: 'Accept selected' }))

  expect(await screen.findByText(/Accepted 2\./)).toBeInTheDocument()
  expect(posts).toEqual([
    { request: 'PRR-1', proposal_ids: ['p1', 'p3'], accept: true, explanation: 'Student record.' },
  ])
  expect(rows()).toHaveLength(1)
})

it('dismisses the whole group with one reason', async () => {
  const posts = serve(2)
  const onClose = setup()
  await screen.findByRole('list', { name: 'Proposals in this group' })
  showPages()
  await userEvent.click(await screen.findByLabelText('Select all 2'))
  await userEvent.click(screen.getByRole('button', { name: 'Dismiss selected' }))
  const confirm = screen.getByRole('button', { name: 'Dismiss 2' })
  expect(confirm).toBeDisabled()
  await userEvent.type(screen.getByLabelText(/Why dismiss them/), 'These are bus numbers.')
  await userEvent.click(confirm)

  expect(await screen.findByText('No proposals are left in this group.')).toBeInTheDocument()
  expect(screen.getByText(/Dismissed 2\./)).toBeInTheDocument()
  expect(posts[0]).toMatchObject({ accept: false, reason: 'These are bus numbers.' })
  await userEvent.click(screen.getByRole('button', { name: 'Back to all proposals' }))
  expect(onClose).toHaveBeenCalled()
})

it('sends a large selection in parts and explains what could not be decided', async () => {
  const posts = serve(45, { stuck: ['p7'] })
  setup()
  await screen.findByRole('list', { name: 'Proposals in this group' })
  showPages()
  await userEvent.click(await screen.findByLabelText('Select all 45'))
  await userEvent.click(screen.getByRole('button', { name: 'Accept selected' }))

  expect(await screen.findByText(/Accepted 44\. 1 could not be decided/)).toBeInTheDocument()
  expect(posts.map((post) => post.proposal_ids.length)).toEqual([20, 20, 5])
  expect(await screen.findByText('Not decided: The record changed.')).toBeInTheDocument()
})

it('says how many were recorded when a later part fails, and keeps the rest selected', async () => {
  serve(25, { failAfter: 1 })
  setup()
  await screen.findByRole('list', { name: 'Proposals in this group' })
  showPages()
  await userEvent.click(await screen.findByLabelText('Select all 25'))
  await userEvent.click(screen.getByRole('button', { name: 'Accept selected' }))
  expect(await screen.findByText('The first 20 were recorded before this.')).toBeInTheDocument()
  expect(await screen.findByLabelText('Select all 5')).toBeChecked()
})

it('decides nothing the reviewer has not been shown', async () => {
  const posts = serve(3)
  setup()
  await userEvent.click(await screen.findByLabelText('Select all 3'))
  const accept = screen.getByRole('button', { name: 'Accept selected' })
  expect(screen.getByText(/3 of the selected have not been shown yet/)).toBeInTheDocument()
  expect(accept).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Dismiss selected' })).toBeDisabled()

  fireEvent.load(screen.getByAltText(/mail-1.pdf, around/))
  fireEvent.load(screen.getByAltText(/mail-2.pdf, around/))
  expect(screen.getByText(/1 of the selected has not been shown yet/)).toBeInTheDocument()
  // A page that cannot be drawn leaves the selection and is decided in its record.
  fireEvent.error(screen.getByAltText(/mail-3.pdf, around/))
  expect(screen.getByLabelText(/Select mail-3.pdf/)).toBeDisabled()
  await userEvent.click(accept)
  expect(await screen.findByText(/Accepted 2\./)).toBeInTheDocument()
  expect(posts[0]?.proposal_ids).toEqual(['p1', 'p2'])
})

it('shows more of a very large group, and says when a page cannot be drawn', async () => {
  serve(120)
  setup()
  expect(await screen.findByText('Showing 100 of 120')).toBeInTheDocument()
  fireEvent.error(screen.getByAltText(/mail-2.pdf, around/))
  expect(screen.getByText(/This page could not be shown/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  expect(await screen.findByLabelText('Select all 119')).toBeInTheDocument()
})
