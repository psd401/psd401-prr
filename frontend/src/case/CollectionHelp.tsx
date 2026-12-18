// ABOUTME: Collect stage helpers: suggested collection tasks a person approves,
// ABOUTME: how suggestions are decided, and asking any staff member to upload records.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { api, unwrap, type Page } from '../api/client'
import { Badge, Button, Card, ErrorNote, Field, Input, Select, Textarea, useToast } from '../ui'
import { PersonLookup } from './PersonLookup'

interface Suggestion {
  id: number
  system_name: string
  system_slug: string
  custodian_title: string
  custodian_email: string
  default_assignee_id: number | null
  source: 'keywords' | 'intent'
  source_label: string
  reason: string
  matched_keywords: string[]
  state: 'suggested' | 'approved' | 'dismissed'
  decided_by_name: string
  decided_at: string | null
  dismiss_reason: string
  task: number | null
}

interface StaffUserChoice {
  id: number
  username: string
  display_name: string
}

export interface UploadInvite {
  id: string
  email: string
  name: string
  instructions: string
  state: 'open' | 'done' | 'nothing_found' | 'cancelled'
  state_label: string
  due_date: string
  expires_at: string
  expired: boolean
  created_by_name: string
  created_at: string
  last_sent_at: string | null
  send_count: number
  upload_count: number
  last_upload_at: string | null
  responded_at: string | null
  response_note: string
  certification_text: string
  certified_name: string
  certified_email: string
  collection_task: number | null
  system_name: string
}

function day(value: string | null) {
  if (!value) return ''
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value)
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function invalidateCase(qc: ReturnType<typeof useQueryClient>, number: string) {
  qc.invalidateQueries({ queryKey: ['collection-suggestions', number] })
  qc.invalidateQueries({ queryKey: ['upload-invites', number] })
  qc.invalidateQueries({ queryKey: ['collection-tasks'] })
  qc.invalidateQueries({ queryKey: ['case-workspace-summary', number] })
}

export function HowCollectionWorks() {
  return (
    <details className="rounded-lg border border-line bg-surface-raised p-4 text-sm text-ink">
      <summary className="cursor-pointer font-heading text-sm font-bold">
        How are collection tasks decided?
      </summary>
      <div className="mt-3 space-y-2">
        <p>
          <strong>Email, Drive, and Chat</strong> are searched through Google Vault, on the Scope
          stage. The AI reads the request, names the people whose mail is wanted, and counts their
          mailboxes. Nothing is exported until you approve the scope.
        </p>
        <p>
          <strong>Every other system</strong> (PowerSchool, Schoology, Skyward, bus video, paper
          files…) is a collection task. The system <em>suggests</em> one in two ways, and you approve
          or dismiss each suggestion below:
        </p>
        <ul className="ml-5 list-disc space-y-1">
          <li>
            <strong>Trigger words.</strong> Each system on the{' '}
            <Link to="/configuration/registry" className="underline">System registry</Link> page has trigger
            words. A request that mentions “IEP” suggests Special Education, “grades” suggests
            PowerSchool, and so on. Edit the words there to change what is suggested.
          </li>
          <li>
            <strong>The AI reading.</strong> When the AI thinks a system holds the records, it
            suggests that system and says why.
          </li>
        </ul>
        <p>
          <strong>Approving</strong> opens the task. It goes to the person you pick, or to the
          system’s default person in the System registry. Only staff with a records role can be
          picked. For anyone else in the district, use <strong>Ask someone for records</strong>: they
          get an email with a link, sign in with Google, upload files, and certify that they searched.
        </p>
        <p>
          Systems marked <strong>urgent hold</strong> (bus video, for example) still open a task and
          send a preservation notice right away, because their recordings can be overwritten before
          anyone reads a suggestion.
        </p>
      </div>
    </details>
  )
}

function SuggestionRow({ number, suggestion, staff }: { number: string; suggestion: Suggestion; staff: StaffUserChoice[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [assignee, setAssignee] = useState(String(suggestion.default_assignee_id ?? ''))
  const [dismissing, setDismissing] = useState(false)
  const [reason, setReason] = useState('')
  const approve = useMutation({
    mutationFn: () =>
      api(`/api/staff/collection-suggestions/${suggestion.id}/approve/`, {
        method: 'POST',
        body: { assigned_to: assignee ? Number(assignee) : null },
      }),
    onSuccess: () => {
      invalidateCase(qc, number)
      toast('success', `Collection task opened for ${suggestion.system_name}.`)
    },
  })
  const dismiss = useMutation({
    mutationFn: () =>
      api(`/api/staff/collection-suggestions/${suggestion.id}/dismiss/`, {
        method: 'POST',
        body: { reason },
      }),
    onSuccess: () => invalidateCase(qc, number),
  })
  return (
    <li className="rounded-lg border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-heading text-sm font-bold text-ink">{suggestion.system_name}</span>
        <Badge tone={suggestion.source === 'intent' ? 'blue' : 'neutral'}>{suggestion.source_label}</Badge>
      </div>
      <p className="mt-1 text-sm text-ink">{suggestion.reason}</p>
      {suggestion.custodian_title && (
        <p className="mt-1 text-xs text-ink-muted">
          Custodian: {suggestion.custodian_title}
          {suggestion.custodian_email ? ` <${suggestion.custodian_email}>` : ''}
        </p>
      )}
      {!dismissing ? (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <Field label="Who searches">
            <Select aria-label={`Who searches ${suggestion.system_name}`} value={assignee} onChange={(event) => setAssignee(event.target.value)}>
              <option value="">Unassigned (records team)</option>
              {staff.map((user) => (
                <option key={user.id} value={user.id}>{user.display_name}</option>
              ))}
            </Select>
          </Field>
          <Button type="button" disabled={approve.isPending} onClick={() => approve.mutate()}>
            Approve task
          </Button>
          <Button type="button" variant="secondary" onClick={() => setDismissing(true)}>
            Dismiss
          </Button>
        </div>
      ) : (
        <div className="mt-2 space-y-2">
          <Field label="Why this system doesn’t need searching (at least 10 characters)">
            <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <div className="flex gap-2">
            <Button type="button" disabled={reason.trim().length < 10 || dismiss.isPending} onClick={() => dismiss.mutate()}>
              Dismiss suggestion
            </Button>
            <Button type="button" variant="secondary" onClick={() => setDismissing(false)}>Cancel</Button>
          </div>
        </div>
      )}
      {approve.isError && <ErrorNote error={approve.error} />}
      {dismiss.isError && <ErrorNote error={dismiss.error} />}
    </li>
  )
}

export function SuggestedTasks({ number, canDecide }: { number: string; canDecide: boolean }) {
  const suggestions = useQuery({
    queryKey: ['collection-suggestions', number],
    queryFn: () =>
      api<{ results: Suggestion[] }>(
        `/api/staff/collection-suggestions/?request=${encodeURIComponent(number)}`,
        { fetchAllPages: false },
      ),
    refetchInterval: 30000,
  })
  const staff = useQuery({
    queryKey: ['staff-users'],
    queryFn: () => api<Page<StaffUserChoice> | StaffUserChoice[]>('/api/staff/staff-users/'),
    enabled: canDecide,
  })
  const rows = suggestions.data?.results ?? []
  const waiting = rows.filter((row) => row.state === 'suggested')
  const decided = rows.filter((row) => row.state !== 'suggested')
  return (
    <Card title={`Suggested collection tasks${waiting.length ? ` (${waiting.length})` : ''}`}>
      {suggestions.isError && <ErrorNote error={suggestions.error} />}
      {suggestions.isSuccess && rows.length === 0 && (
        <p className="text-sm text-ink-muted">
          No systems are suggested for this request. Email, Drive, and Chat are covered by the scope.
        </p>
      )}
      {waiting.length > 0 && (
        canDecide ? (
          <ul className="space-y-3" aria-label="Suggested collection tasks">
            {waiting.map((row) => (
              <SuggestionRow key={row.id} number={number} suggestion={row} staff={staff.data ? unwrap(staff.data) : []} />
            ))}
          </ul>
        ) : (
          <ul className="space-y-2 text-sm">
            {waiting.map((row) => <li key={row.id}>{row.system_name}: {row.reason}</li>)}
          </ul>
        )
      )}
      {decided.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-ink-muted">Decided ({decided.length})</summary>
          <ul className="mt-2 space-y-1">
            {decided.map((row) => (
              <li key={row.id} className="text-ink">
                {row.system_name}: {row.state === 'approved' ? 'task opened' : `dismissed — ${row.dismiss_reason}`}
                {row.decided_by_name ? ` (${row.decided_by_name}, ${day(row.decided_at)})` : ''}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  )
}

const STATE_TONES: Record<UploadInvite['state'], 'neutral' | 'blue' | 'green' | 'amber'> = {
  open: 'blue',
  done: 'green',
  nothing_found: 'green',
  cancelled: 'neutral',
}

function InviteRow({ number, invite, canManage }: { number: string; invite: UploadInvite; canManage: boolean }) {
  const qc = useQueryClient()
  const toast = useToast()
  const remind = useMutation({
    mutationFn: () => api(`/api/staff/upload-invites/${invite.id}/remind/`, { method: 'POST', body: {} }),
    onSuccess: () => {
      invalidateCase(qc, number)
      toast('success', `A fresh link went to ${invite.email}.`)
    },
  })
  const cancel = useMutation({
    mutationFn: () => api(`/api/staff/upload-invites/${invite.id}/cancel/`, { method: 'POST', body: { reason: '' } }),
    onSuccess: () => invalidateCase(qc, number),
  })
  const overdue = invite.state === 'open' && new Date(`${invite.due_date}T23:59:59`) < new Date()
  return (
    <li className="rounded-lg border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-heading text-sm font-bold text-ink">{invite.name || invite.email}</span>
        {invite.name && <span className="text-xs text-ink-muted">{invite.email}</span>}
        <Badge tone={overdue ? 'amber' : STATE_TONES[invite.state]}>
          {overdue ? 'Past due' : invite.state_label}
        </Badge>
        {invite.system_name && <span className="text-xs text-ink-muted">for {invite.system_name}</span>}
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        Asked {day(invite.created_at)} by {invite.created_by_name || 'the records team'} · due {day(invite.due_date)}
        {invite.send_count > 1 ? ` · ${invite.send_count - 1} reminder${invite.send_count > 2 ? 's' : ''}` : ''}
        {' · '}{invite.upload_count} file{invite.upload_count === 1 ? '' : 's'} uploaded
        {invite.expired ? ' · link expired' : ''}
      </p>
      <p className="mt-1 whitespace-pre-wrap text-sm text-ink">{invite.instructions}</p>
      {invite.certification_text && (
        <blockquote className="mt-2 rounded border-l-4 border-success bg-success-soft px-3 py-2 text-sm text-ink">
          “{invite.certification_text}”
          <span className="mt-1 block text-xs text-ink-muted">
            Signed {invite.certified_name} ({invite.certified_email}), {day(invite.responded_at)}
            {invite.response_note ? ` · Note: ${invite.response_note}` : ''}
          </span>
        </blockquote>
      )}
      {canManage && invite.state === 'open' && (
        <div className="mt-2 flex gap-2">
          <Button type="button" variant="secondary" disabled={remind.isPending} onClick={() => remind.mutate()}>
            Send reminder
          </Button>
          <Button type="button" variant="ghost" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
            Stop asking
          </Button>
        </div>
      )}
      {remind.isError && <ErrorNote error={remind.error} />}
      {cancel.isError && <ErrorNote error={cancel.error} />}
    </li>
  )
}

export function AskForRecords({ number, canManage, closed }: { number: string; canManage: boolean; closed: boolean }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [instructions, setInstructions] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [open, setOpen] = useState(false)
  const invites = useQuery({
    queryKey: ['upload-invites', number],
    queryFn: () =>
      api<{ results: UploadInvite[] }>(
        `/api/staff/upload-invites/?request=${encodeURIComponent(number)}`,
        { fetchAllPages: false },
      ),
    refetchInterval: 30000,
  })
  const create = useMutation({
    mutationFn: () =>
      api<UploadInvite>('/api/staff/upload-invites/', {
        method: 'POST',
        body: { request: number, email, name, instructions, due_date: dueDate || null },
      }),
    onSuccess: (invite) => {
      invalidateCase(qc, number)
      toast('success', `Asked ${invite.name || invite.email} for records. They have an email with their link.`)
      setEmail('')
      setName('')
      setInstructions('')
      setDueDate('')
      setOpen(false)
    },
  })
  const rows = invites.data?.results ?? []
  const submit = (event: FormEvent) => {
    event.preventDefault()
    create.mutate()
  }
  return (
    <Card
      title="Ask someone for records"
      actions={canManage && !closed && !open
        ? <Button type="button" onClick={() => setOpen(true)}>Ask someone</Button>
        : undefined}
    >
      <p className="mb-3 text-sm text-ink-muted">
        For records only a staff member has: their own files, paper, phone, or a system we can’t
        reach. They get an email with a personal link. They sign in with their district Google
        account, upload what they find, and certify that it’s everything, or that they have
        nothing. Files are scanned and land in Review like any record.
      </p>
      {open && (
        <form onSubmit={submit} className="mb-4 space-y-3 rounded-lg border border-line p-3">
          <PersonLookup
            label="Who has the records"
            canRefresh
            onPick={(person) => {
              setEmail(person.email)
              setName(person.name)
            }}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="District email">
              <Input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@psd401.net" />
            </Field>
            <Field label="Name (optional)">
              <Input value={name} onChange={(event) => setName(event.target.value)} />
            </Field>
          </div>
          <Field
            label="What you need from them"
            hint="This is all they see: write what to look for and where. Don’t paste the requester’s details."
          >
            <Textarea
              rows={5}
              required
              minLength={20}
              value={instructions}
              onChange={(event) => setInstructions(event.target.value)}
              placeholder="Please search your email, Google Drive, phone, and paper files for any records about … from … to …."
            />
          </Field>
          <Field label="Due" hint="Optional; three business days if left blank.">
            <Input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
          </Field>
          {create.isError && <ErrorNote error={create.error} />}
          <div className="flex gap-2">
            <Button type="submit" disabled={create.isPending || !email || instructions.trim().length < 20}>
              Send the request
            </Button>
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          </div>
        </form>
      )}
      {invites.isError && <ErrorNote error={invites.error} />}
      {rows.length > 0 ? (
        <ul className="space-y-3" aria-label="Upload requests">
          {rows.map((invite) => (
            <InviteRow key={invite.id} number={number} invite={invite} canManage={canManage} />
          ))}
        </ul>
      ) : (
        invites.isSuccess && <p className="text-sm text-ink-muted">Nobody has been asked yet.</p>
      )}
    </Card>
  )
}
