// ABOUTME: Suggested collection tasks are approved or dismissed by a person, and
// ABOUTME: any staff member can be asked for records by name with a personal link.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { ToastProvider } from '../ui'
import { AskForRecords, HowCollectionWorks, SuggestedTasks, type UploadInvite } from './CollectionHelp'

afterEach(() => vi.unstubAllGlobals())

type Handler = (url: string, init?: RequestInit) => unknown

function stubFetch(handler: Handler) {
  const calls: { url: string; method: string; body: unknown }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const result = handler(url, init)
    const [status, body] = Array.isArray(result) && typeof result[0] === 'number' ? result : [200, result]
    return { ok: status < 400, status, text: async () => JSON.stringify(body) } as Response
  }))
  return calls
}

function wrap(children: ReactNode) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <ToastProvider>{children}</ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const suggestion = (id: number, name: string, state = 'suggested') => ({
  id, system_name: name, system_slug: name.toLowerCase(), custodian_title: 'Director', custodian_email: 'dir@psd401.net',
  default_assignee_id: 7, source: 'keywords', source_label: 'Trigger words', reason: `The request mentions ${name}.`,
  matched_keywords: [], state, decided_by_name: state === 'suggested' ? '' : 'Rae Officer',
  decided_at: state === 'suggested' ? null : '2026-12-17T10:00:00Z', dismiss_reason: state === 'dismissed' ? 'Nothing there.' : '', task: null,
})

it('explains how collection tasks are decided and links the registry', () => {
  wrap(<HowCollectionWorks />)
  expect(screen.getByRole('link', { name: 'System registry' })).toHaveAttribute('href', '/configuration/registry')
})

it('approves a suggestion with the chosen person and dismisses another with a reason', async () => {
  let rows = [suggestion(1, 'Schoology'), suggestion(2, 'PowerSchool'), suggestion(3, 'Paper', 'dismissed')]
  const calls = stubFetch((url, init) => {
    if (url.startsWith('/api/staff/staff-users/')) return [{ id: 7, username: 'aide', display_name: 'Ada Aide' }, { id: 8, username: 'b', display_name: 'Bo Clerk' }]
    if (init?.method === 'POST') {
      rows = rows.map((row) => (url.includes(`/${row.id}/`) ? { ...row, state: url.endsWith('approve/') ? 'approved' : 'dismissed' } : row))
      return [201, { task_id: 99 }]
    }
    return { results: rows }
  })
  const user = userEvent.setup()
  wrap(<SuggestedTasks number="PRR-2026-0001" canDecide />)

  expect(await screen.findByText('Suggested collection tasks (2)')).toBeInTheDocument()
  const list = screen.getByRole('list', { name: 'Suggested collection tasks' })
  const schoology = within(list).getByText('Schoology').closest('li') as HTMLElement
  await waitFor(() => expect(within(schoology).getByRole('option', { name: 'Bo Clerk' })).toBeInTheDocument())
  await user.selectOptions(within(schoology).getByLabelText('Who searches Schoology'), '8')
  await user.click(within(schoology).getByRole('button', { name: 'Approve task' }))
  await waitFor(() =>
    expect(calls).toContainEqual({ url: '/api/staff/collection-suggestions/1/approve/', method: 'POST', body: { assigned_to: 8 } }),
  )

  const powerschool = within(list).getByText('PowerSchool').closest('li') as HTMLElement
  await user.click(within(powerschool).getByRole('button', { name: 'Dismiss' }))
  const confirm = within(powerschool).getByRole('button', { name: 'Dismiss suggestion' })
  expect(confirm).toBeDisabled()
  await user.type(within(powerschool).getByRole('textbox'), 'No grades are asked for.')
  await user.click(confirm)
  await waitFor(() =>
    expect(calls).toContainEqual({
      url: '/api/staff/collection-suggestions/2/dismiss/', method: 'POST', body: { reason: 'No grades are asked for.' },
    }),
  )
  expect(await screen.findByText(/Decided \(/)).toBeInTheDocument()
})

it('shows suggestions read-only to staff who cannot decide', async () => {
  stubFetch(() => ({ results: [suggestion(1, 'Schoology')] }))
  wrap(<SuggestedTasks number="PRR-2026-0001" canDecide={false} />)
  expect(await screen.findByText(/Schoology: The request mentions Schoology./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Approve task' })).not.toBeInTheDocument()
})

const invite = (overrides: Partial<UploadInvite> = {}): UploadInvite => ({
  id: 'abc', email: 'coach@psd401.net', name: 'Pat Coach', instructions: 'Texts about tryouts.', state: 'open',
  state_label: 'Waiting', due_date: '2099-01-05', expires_at: '2099-01-10T00:00:00Z', expired: false,
  created_by_name: 'Rae Officer', created_at: '2026-12-17T10:00:00Z', last_sent_at: null, send_count: 2,
  upload_count: 0, last_upload_at: null, responded_at: null, response_note: '', certification_text: '',
  certified_name: '', certified_email: '', collection_task: null, system_name: '', ...overrides,
})

it('asks a person found by name for records', async () => {
  let rows: UploadInvite[] = []
  const calls = stubFetch((url, init) => {
    if (url.startsWith('/api/staff/district-directory/sync/')) return { google: 120, known: 4, error: '' }
    if (url.startsWith('/api/staff/district-directory/')) {
      return { results: [{ email: 'avery.lindqvist@psd401.net', name: 'Avery Lindqvist', title: 'Principal', department: '' }], google_connected: true, known_people: 4 }
    }
    if (init?.method === 'POST') {
      const created = invite({ id: 'new', email: 'avery.lindqvist@psd401.net', name: 'Avery Lindqvist', send_count: 1 })
      rows = [created]
      return [201, created]
    }
    return { results: rows }
  })
  const user = userEvent.setup()
  wrap(<AskForRecords number="PRR-2026-0178" canManage closed={false} />)

  expect(await screen.findByText('Nobody has been asked yet.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Ask someone' }))
  await user.click(screen.getByRole('button', { name: 'Refresh the directory' }))
  expect(await screen.findByText(/Refreshed 120 Google accounts/)).toBeInTheDocument()
  await user.type(screen.getByRole('combobox'), 'avery')
  await screen.findByRole('option', { name: /Avery Lindqvist/ })
  await user.keyboard('{Enter}')
  expect(screen.getByLabelText('District email')).toHaveValue('avery.lindqvist@psd401.net')
  await user.type(screen.getByLabelText(/What you need from them/), 'Email with the coach about spring tryouts.')
  await user.click(screen.getByRole('button', { name: 'Send the request' }))

  await waitFor(() =>
    expect(calls).toContainEqual({
      url: '/api/staff/upload-invites/', method: 'POST',
      body: {
        request: 'PRR-2026-0178', email: 'avery.lindqvist@psd401.net', name: 'Avery Lindqvist',
        instructions: 'Email with the coach about spring tryouts.', due_date: null,
      },
    }),
  )
  expect(await screen.findByRole('list', { name: 'Upload requests' })).toHaveTextContent('Avery Lindqvist')
})

it('shows each answer, its signed certification, and lets the officer remind or stop asking', async () => {
  const calls = stubFetch((_url, init) => {
    if (init?.method === 'POST') return invite()
    return {
      results: [
        invite(),
        invite({
          id: 'done', name: 'Sam Signed', state: 'nothing_found', state_label: 'Has no records',
          certification_text: 'I have no responsive records.', certified_name: 'Sam Signed',
          certified_email: 'sam@psd401.net', responded_at: '2026-12-17T12:00:00Z', response_note: 'Checked my phone.',
        }),
      ],
    }
  })
  const user = userEvent.setup()
  wrap(<AskForRecords number="PRR-2026-0001" canManage closed={false} />)

  expect(await screen.findByText(/“I have no responsive records.”/)).toBeInTheDocument()
  expect(screen.getByText(/Signed Sam Signed \(sam@psd401.net\)/)).toHaveTextContent('Note: Checked my phone.')
  expect(screen.getAllByText(/1 reminder/).length).toBeGreaterThan(0)
  await user.click(screen.getByRole('button', { name: 'Send reminder' }))
  await user.click(screen.getByRole('button', { name: 'Stop asking' }))
  await waitFor(() => {
    expect(calls.map((call) => call.url)).toContain('/api/staff/upload-invites/abc/remind/')
    expect(calls.map((call) => call.url)).toContain('/api/staff/upload-invites/abc/cancel/')
  })
})
