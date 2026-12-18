// ABOUTME: The invited staff member's upload page: nothing but a sign-in button
// ABOUTME: until Google confirms the account, then upload and a signed certification.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { PublicUpload } from './PublicUpload'

afterEach(() => vi.unstubAllGlobals())

const signedIn = {
  open: true, state: 'open', email_hint: 'c••••@psd401.net', signed_in: true, sign_in_mismatch: false,
  google_sign_in: true, email: 'coach@psd401.net', request_number: 'PRR-2026-0009',
  instructions: 'Texts about spring tryouts.', due_date: '2026-12-22', upload_count: 0,
  certifications: { all_records: 'These are all my records.', no_records: 'I have no records.' },
  certified_name: '', certification_text: '',
}

function setup(status: object | [number, object], onPost?: (url: string, init: RequestInit) => [number, object]) {
  let current = status
  const posts: { url: string; init: RequestInit }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (init?.method === 'POST') {
      posts.push({ url, init })
      const [code, body] = onPost ? onPost(url, init) : [200, {}]
      return { ok: code < 400, status: code, json: async () => body } as Response
    }
    const [code, body] = Array.isArray(current) ? current : [200, current]
    return { ok: code < 400, status: code, json: async () => body } as Response
  }))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/upload/tok123']}>
        <Routes><Route path="/upload/:token" element={<PublicUpload />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { posts, user: userEvent.setup(), setStatus: (next: object) => { current = next } }
}

it('asks for Google sign-in before showing anything', async () => {
  setup({ ...signedIn, signed_in: false, sign_in_mismatch: true, instructions: undefined })
  const link = await screen.findByRole('link', { name: 'Sign in with Google' })
  expect(link).toHaveAttribute('href', '/api/public/upload-invites/tok123/sign-in/')
  expect(screen.getByRole('alert')).toHaveTextContent('different account')
  expect(screen.queryByText('Texts about spring tryouts.')).not.toBeInTheDocument()
})

it('tells the person when a link is not valid', async () => {
  setup([403, { detail: 'This link is not valid.' }])
  expect(await screen.findByRole('alert')).toHaveTextContent('isn’t valid')
})

it('uploads files and then signs the certification', async () => {
  const { posts, user, setStatus } = setup(signedIn, (url) =>
    url.endsWith('/files/')
      ? [200, { added_count: 1, results: [{ filename: 'texts.pdf', outcome: 'added', detail: '' }, { filename: 'x.exe', outcome: 'infected', detail: '' }] }]
      : [200, { state: 'done' }],
  )
  expect(await screen.findByText('Texts about spring tryouts.')).toBeInTheDocument()
  expect(screen.getByRole('radio', { name: /These are all my records/ })).toBeDisabled()

  setStatus({ ...signedIn, upload_count: 1 })
  await user.upload(screen.getByLabelText('Choose files to upload'), new File(['%PDF'], 'texts.pdf', { type: 'application/pdf' }))
  expect(await screen.findByText('texts.pdf: Uploaded')).toBeInTheDocument()
  expect(screen.getByText(/x.exe: Refused/)).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('radio', { name: /These are all my records/ })).toBeEnabled())

  await user.click(screen.getByRole('radio', { name: /These are all my records/ }))
  await user.type(screen.getByLabelText('Type your full name to sign'), 'Pat Coach')
  setStatus({ ...signedIn, upload_count: 1, state: 'done', certification_text: 'These are all my records.', certified_name: 'Pat Coach' })
  await user.click(screen.getByRole('button', { name: 'Sign and finish' }))

  const certify = posts.find((post) => post.url.endsWith('/certify/'))
  await waitFor(() => expect(certify).toBeDefined())
  expect(JSON.parse(String(posts.find((post) => post.url.endsWith('/certify/'))?.init.body))).toEqual({
    choice: 'all_records', signed_name: 'Pat Coach', note: '',
  })
  expect(await screen.findByText('Thank you, you’re done.')).toBeInTheDocument()
})
