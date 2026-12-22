// ABOUTME: Asking for approval holds one package until someone else approves it;
// ABOUTME: the closure letter follows the final installment once it is delivered.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { Decisions } from './Decisions'
import { Installments } from './Installments'

const NUMBER = 'PRR-2026-0042'
const RECORD = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'

const prepared = {
  id: 7,
  request_number: NUMBER,
  sequence: 1,
  item_count: 2,
  fee_amount: '0.00',
  fee_paid_at: null,
  released_at: null as string | null,
  released_as_final: null as boolean | null,
  download_expires_at: null,
  package_prepared_at: '2026-12-21T18:00:00Z',
  package_prepared_by_username: 'asking-officer',
  package_size: 4096,
  has_exemptions: false,
  exemption_log_ready: false,
  exemption_log_prepared_at: null,
  exemption_log_prepared_by_username: null,
  download_count: 0,
  last_downloaded_at: null,
  requires_access_code: false,
  access_code_set_at: null,
  revoked_at: null,
  revoked_by_username: null,
  revocation_reason: '',
  record_item_ids: [RECORD],
  contents_locked: true,
}

const waiting = {
  state: 'waiting',
  is_final: true,
  note: 'Small one.',
  requested_by: 'Asking Officer',
  requested_at: '2026-12-21T19:00:00Z',
  waiting_on: ['First Approver', 'Second Approver'],
  decided_by: null,
  decided_at: null,
  reason: '',
  can_answer: false,
}
const answered = { ...waiting, waiting_on: [], decided_by: 'First Approver', decided_at: '2026-12-21T20:00:00Z' }

function response(payload: unknown, status = 200) {
  return { ok: status < 400, status, text: async () => JSON.stringify(payload) }
}
const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

function stub(
  installment: object,
  { blockers = [] as object[], status = 'installment', post }: {
    blockers?: object[]
    status?: string
    post?: (url: string) => ReturnType<typeof response>
  } = {},
) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, options?: RequestInit) => {
    const url = String(input)
    if (options?.method === 'POST') return post ? post(url) : response({})
    if (url.includes('/closure-readiness/')) return response({ ready: blockers.length === 0, counts: {}, blockers })
    if (url.includes('/workspace-summary/')) return response({ legal_status: status })
    if (url.startsWith('/api/staff/installments/')) return response(page([installment]))
    return response(page([]))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function show(element: React.ReactNode) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        {element}
      </QueryClientProvider>
    </MemoryRouter>,
  )
  return userEvent.setup()
}
const showReleases = () => show(<Installments roles={['records_officer']} requestNumber={NUMBER} />)
const posts = (mock: ReturnType<typeof stub>) => mock.mock.calls
  .filter(([, options]) => options?.method === 'POST')
  .map(([url, options]) => [String(url), JSON.parse(String(options?.body))])

afterEach(() => {
  vi.unstubAllGlobals()
})

it('asks for approval of the built package with a note', async () => {
  const fetchMock = stub(prepared)
  const user = showReleases()

  await user.click(await screen.findByRole('button', { name: 'Ask for approval first' }))
  const dialog = screen.getByRole('dialog', { name: 'Ask for approval' })
  await user.click(within(dialog).getByRole('checkbox'))
  await user.type(within(dialog).getByLabelText(/Note for the approver/), 'Two sets of minutes.')
  await user.click(within(dialog).getByRole('button', { name: 'Ask for approval' }))

  await waitFor(() => expect(posts(fetchMock)).toEqual([['/api/staff/decision-batches/', {
    kind: 'release',
    payload: { installment_id: 7, is_final: true },
    evidence_summary: 'Two sets of minutes.',
  }]]))
})

it('offers no release anywhere while the package waits', async () => {
  stub({ ...prepared, release_approval: waiting })
  showReleases()

  expect(await screen.findByText('Waiting for approval from First Approver or Second Approver.')).toBeInTheDocument()
  expect(screen.getByText('Waiting for approval')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Release and send' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Change this package' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Ask for approval/ })).not.toBeInTheDocument()
})

it('links an approver from the case to the place they answer', async () => {
  stub({ ...prepared, release_approval: { ...waiting, can_answer: true } })
  showReleases()
  expect(await screen.findByRole('link', { name: 'Approve or send back' })).toHaveAttribute('href', '/decisions')
})

it('releases an approved package the way it was approved', async () => {
  const fetchMock = stub(
    { ...prepared, release_approval: { ...answered, state: 'approved' } },
    { post: () => response({ ...prepared, download_url: 'https://example.org/d', correspondence_id: 'c' }) },
  )
  const user = showReleases()

  expect(await screen.findByText(/Approved by First Approver/)).toBeInTheDocument()
  await user.click(within(screen.getByRole('list', { name: 'Release steps' })).getByRole('button', { name: 'Release and send' }))
  const dialog = screen.getByRole('dialog', { name: 'Release installment' })
  expect(within(dialog).getByRole('checkbox')).toBeChecked()
  expect(within(dialog).getByRole('checkbox')).toBeDisabled()
  await user.click(within(dialog).getByRole('button', { name: 'Release and send' }))
  await waitFor(() => expect(posts(fetchMock)).toEqual([
    ['/api/staff/installments/7/release-and-send/', { is_final: true }],
  ]))
})

it('shows why a package was sent back and lets it be changed or asked about again', async () => {
  const fetchMock = stub({ ...prepared, release_approval: { ...answered, state: 'sent_back', reason: 'Page 3 shows a phone number.' } })
  const user = showReleases()

  expect(await screen.findByText('Page 3 shows a phone number.')).toBeInTheDocument()
  expect(screen.getByText('Needs approval')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Release and send' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Ask for approval again' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Change this package' }))
  await waitFor(() => expect(posts(fetchMock)).toEqual([['/api/staff/installments/7/reopen-package/', {}]]))
})

it('keeps the reason in view while a sent-back package is being corrected', async () => {
  stub({
    ...prepared, package_prepared_at: null, contents_locked: false,
    release_approval: { ...answered, state: 'sent_back', reason: 'Leave out the second file.' },
  })
  showReleases()
  expect(await screen.findByText('Leave out the second file.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Ask for approval/ })).not.toBeInTheDocument()
})

const released = { ...prepared, released_at: '2026-12-21T21:00:00Z', released_as_final: true }

it('sends the closure letter after the final installment, and retries the same draft', async () => {
  let sends = 0
  const fetchMock = stub(released, {
    post: (url) => {
      if (url.includes('closure-drafts')) {
        return response({ batch_id: 'b', succeeded: [{ request_number: NUMBER, correspondence_id: 'draft-1' }], failed: [] })
      }
      sends += 1
      return sends === 1
        ? response({ batch_id: 'b', succeeded: [], failed: [{ request_number: NUMBER, detail: 'Gmail is unavailable.' }] })
        : response({ batch_id: 'b', succeeded: [{ request_number: NUMBER, correspondence_id: 'draft-1' }], failed: [] })
    },
  })
  const user = showReleases()

  await user.click(await screen.findByRole('button', { name: 'Send closure letter…' }))
  const dialog = screen.getByRole('dialog', { name: 'Send closure letter' })
  expect(within(dialog).getByLabelText(/What the District produced/)).toHaveValue('The District produced 2 records in 1 installment.')
  await user.click(within(dialog).getByRole('button', { name: 'Send letter and close' }))
  expect(await within(dialog).findByText(/Gmail is unavailable/)).toBeInTheDocument()
  await user.click(within(dialog).getByRole('button', { name: 'Send letter and close' }))

  expect(await screen.findByText(/closure letter is on its way/)).toBeInTheDocument()
  expect(posts(fetchMock).map(([url]) => url)).toEqual([
    '/api/staff/correspondence/batch/closure-drafts/',
    '/api/staff/correspondence/batch/approve-and-send/',
    '/api/staff/correspondence/batch/approve-and-send/',
  ])
})

it('waits for the release notice before offering the closure letter', async () => {
  stub(released, { blockers: [
    { code: 'undelivered_release_notices', label: 'Confirm delivery of every installment notice', count: 1, tab: 'messages' },
    { code: 'open_tasks', label: 'Complete open collection tasks', count: 1, tab: 'collection' },
  ] })
  showReleases()
  expect(await screen.findByText(/Waiting for earlier messages/)).toBeInTheDocument()
  expect(screen.getByText(/complete open collection tasks/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Send closure letter…' })).toBeDisabled()
})

it.each([
  ['a closed request', released, 'fulfilled'],
  ['a partial release', { ...released, released_as_final: false }, 'installment'],
])('offers no closure letter on %s', async (_name, row, status) => {
  stub(row, { status })
  showReleases()
  await screen.findByText('Released', { selector: 'span' })
  expect(screen.queryByText('Closure letter')).not.toBeInTheDocument()
})

it('lets an approver open each record and send a release back in plain words', async () => {
  const batch = {
    id: 'b1', kind: 'release', request_number: NUMBER,
    payload: { installment_id: 7, sequence: 1, is_final: true, record_item_ids: [RECORD] },
    evidence_summary: 'Small one.', proposed_by_username: 'asking-officer', created_at: '2026-12-21T19:00:00Z',
    state: 'proposed', decided_by_username: null, decided_at: null, decision_reason: '', result: {},
    records: [{ id: RECORD, original_filename: 'minutes.pdf', review_state: 'responsive' }],
  }
  const fetchMock = vi.fn(async (_input: RequestInfo | URL, options?: RequestInit) => (
    options?.method === 'POST' ? response(batch) : response(page([batch]))
  ))
  vi.stubGlobal('fetch', fetchMock)
  const user = show(<Decisions />)

  expect(await screen.findByText(/Release installment 1, 1 record, to the requester.*Approving sends nothing; asking-officer sends it/)).toBeInTheDocument()
  expect(screen.getByText('Small one.')).toBeVisible()
  expect(screen.getByRole('link', { name: 'minutes.pdf' })).toHaveAttribute('href', `/requests/${NUMBER}/review?view=records&item=${RECORD}`)
  await user.click(screen.getByRole('button', { name: 'Send back' }))
  await user.type(screen.getByLabelText(/What needs to change/), 'Page 3 shows a phone number.')
  await user.click(screen.getByRole('button', { name: 'Send back' }))
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
    '/api/staff/decision-batches/b1/reject/', expect.objectContaining({ method: 'POST' }),
  ))
})
