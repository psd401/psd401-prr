// ABOUTME: The page a district staff member opens from an upload invitation:
// ABOUTME: sign in with Google, upload records, and certify the search is complete.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { useParams } from 'react-router'
import { Button } from '../ui'
import { PublicRequestLayout } from './PublicRequestLayout'

interface InviteStatus {
  open: boolean
  state: 'open' | 'done' | 'nothing_found' | 'cancelled'
  email_hint: string
  signed_in: boolean
  sign_in_mismatch: boolean
  google_sign_in: boolean
  email?: string
  request_number?: string
  instructions?: string
  due_date?: string
  upload_count?: number
  certifications?: { all_records: string; no_records: string }
  certified_name?: string
  certification_text?: string
}

interface UploadResult {
  filename: string
  outcome: string
  detail: string
}

function csrf() {
  return document.cookie.split('; ').find((c) => c.startsWith('csrftoken='))?.split('=')[1] ?? ''
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers: { Accept: 'application/json', ...(init.method && init.method !== 'GET' ? { 'X-CSRFToken': csrf() } : {}), ...(init.headers ?? {}) },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error((data as { detail?: string }).detail ?? `Something went wrong (${response.status}).`)
  return data as T
}

const OUTCOME_TEXT: Record<string, string> = {
  added: 'Uploaded',
  duplicate: 'Already uploaded',
  empty: 'Empty file, skipped',
  infected: 'Refused: the virus scan found a problem',
  scanner_unavailable: 'Not uploaded: the virus scanner is unavailable, try again later',
  case_closed: 'Not uploaded: this request is closed',
  not_authorized: 'Not uploaded: this link is no longer open',
}

export function PublicUpload() {
  const { token = '' } = useParams<{ token: string }>()
  const qc = useQueryClient()
  const base = `/api/public/upload-invites/${encodeURIComponent(token)}`
  const status = useQuery({
    queryKey: ['upload-invite', token],
    queryFn: () => call<InviteStatus>(`${base}/`),
    retry: false,
  })
  const fileInput = useRef<HTMLInputElement>(null)
  const [results, setResults] = useState<UploadResult[]>([])
  const [choice, setChoice] = useState<'all_records' | 'no_records' | ''>('')
  const [signedName, setSignedName] = useState('')
  const [note, setNote] = useState('')

  const upload = useMutation({
    mutationFn: async (files: FileList) => {
      const body = new FormData()
      Array.from(files).forEach((file) => body.append('files', file))
      return call<{ added_count: number; results: UploadResult[] }>(`${base}/files/`, { method: 'POST', body })
    },
    onSuccess: (data) => {
      setResults((current) => [...data.results, ...current])
      if (fileInput.current) fileInput.current.value = ''
      qc.invalidateQueries({ queryKey: ['upload-invite', token] })
    },
  })
  const certify = useMutation({
    mutationFn: () =>
      call(`${base}/certify/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ choice, signed_name: signedName, note }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['upload-invite', token] }),
  })

  const data = status.data
  const submitCertification = (event: FormEvent) => {
    event.preventDefault()
    certify.mutate()
  }

  return (
    <PublicRequestLayout>
      <section className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface-raised p-6 shadow-(--shadow-card) sm:p-10">
        <h1 className="text-3xl font-bold">Records needed</h1>
        {status.isPending && <p className="mt-4 text-ink-muted">Opening your link…</p>}
        {status.isError && (
          <p className="mt-4 text-ink" role="alert">
            This link isn’t valid. Ask the Public Records team for a new one.
          </p>
        )}
        {data && !data.signed_in && (
          <div className="mt-4 space-y-4">
            <p className="text-ink">
              The Public Records team asked <strong>{data.email_hint}</strong> for records. Sign in with
              that district Google account to see what’s needed and upload files.
            </p>
            {data.sign_in_mismatch && (
              <p className="rounded-lg border border-warning bg-warning-soft px-4 py-3 text-sm text-warning-ink" role="alert">
                You signed in with a different account. Sign in as {data.email_hint}. If Google
                signs you in automatically, choose “Use another account”.
              </p>
            )}
            {!data.open && <p className="text-ink-muted">This link is no longer open.</p>}
            {data.open && (
              <a
                href={`${base}/sign-in/`}
                className="nx-btn nx-btn--primary inline-flex min-h-10 items-center px-5 font-semibold"
              >
                Sign in with Google
              </a>
            )}
          </div>
        )}
        {data?.signed_in && (
          <div className="mt-4 space-y-6">
            <p className="text-ink-muted">
              Signed in as {data.email}. Request <strong className="text-ink">{data.request_number}</strong>
              {data.due_date ? <>, due <strong className="text-ink">{new Date(`${data.due_date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</strong></> : null}.
            </p>
            <div className="rounded-xl border-l-4 border-flow bg-flow-soft px-5 py-4">
              <p className="font-heading text-xs font-semibold uppercase tracking-[0.08em] text-success-ink">What we need</p>
              <p className="mt-2 whitespace-pre-wrap text-ink">{data.instructions}</p>
            </div>

            {data.state !== 'open' ? (
              <div className="rounded-xl border border-success bg-success-soft px-5 py-4" role="status">
                <p className="font-semibold text-ink">Thank you, you’re done.</p>
                {data.certification_text && (
                  <p className="mt-2 text-sm text-ink">“{data.certification_text}” Signed {data.certified_name}.</p>
                )}
              </div>
            ) : !data.open ? (
              <p className="text-ink-muted">This link is no longer open. Ask the Public Records team for a new one.</p>
            ) : (
              <>
                <div className="space-y-3">
                  <h2 className="text-xl font-bold">1. Upload what you find</h2>
                  <p className="text-sm text-ink-muted">
                    Any kind of file: documents, PDFs, photos, saved emails, spreadsheets. Each file is
                    checked for viruses. Please don’t edit or remove anything first.
                  </p>
                  <input
                    ref={fileInput}
                    type="file"
                    multiple
                    aria-label="Choose files to upload"
                    className="block w-full text-sm"
                    onChange={(event) => {
                      if (event.target.files?.length) upload.mutate(event.target.files)
                    }}
                  />
                  {upload.isPending && <p className="text-sm text-ink-muted" role="status">Uploading and scanning…</p>}
                  {upload.isError && <p className="text-sm text-danger-ink" role="alert">{upload.error.message}</p>}
                  <p className="text-sm text-ink">
                    {data.upload_count ?? 0} file{data.upload_count === 1 ? '' : 's'} uploaded so far.
                  </p>
                  {results.length > 0 && (
                    <ul className="space-y-1 text-sm" aria-label="Upload results">
                      {results.map((result, index) => (
                        <li key={`${result.filename}-${index}`} className={result.outcome === 'added' ? 'text-ink' : 'text-warning-ink'}>
                          {result.filename}: {OUTCOME_TEXT[result.outcome] ?? result.outcome}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <form onSubmit={submitCertification} className="space-y-3 border-t border-line pt-6">
                  <h2 className="text-xl font-bold">2. Certify your search</h2>
                  <fieldset className="space-y-2">
                    <legend className="sr-only">Your certification</legend>
                    <label className="flex gap-3 rounded-lg border border-line p-3">
                      <input
                        type="radio"
                        name="certification"
                        checked={choice === 'all_records'}
                        disabled={!data.upload_count}
                        onChange={() => setChoice('all_records')}
                      />
                      <span className="text-sm text-ink">
                        {data.certifications?.all_records}
                        {!data.upload_count && <span className="block text-xs text-ink-muted">Upload your files first.</span>}
                      </span>
                    </label>
                    <label className="flex gap-3 rounded-lg border border-line p-3">
                      <input
                        type="radio"
                        name="certification"
                        checked={choice === 'no_records'}
                        onChange={() => setChoice('no_records')}
                      />
                      <span className="text-sm text-ink">{data.certifications?.no_records}</span>
                    </label>
                  </fieldset>
                  <label className="nx-field">
                    <span className="nx-field__label">Anything we should know (optional)</span>
                    <textarea className="nx-textarea" rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
                  </label>
                  <label className="nx-field">
                    <span className="nx-field__label">Type your full name to sign</span>
                    <input className="nx-input" required value={signedName} onChange={(event) => setSignedName(event.target.value)} />
                  </label>
                  {certify.isError && <p className="text-sm text-danger-ink" role="alert">{certify.error.message}</p>}
                  <Button type="submit" disabled={!choice || signedName.trim().length < 3 || certify.isPending}>
                    Sign and finish
                  </Button>
                </form>
              </>
            )}
          </div>
        )}
      </section>
    </PublicRequestLayout>
  )
}
