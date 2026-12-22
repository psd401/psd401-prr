// ABOUTME: Every pending redaction proposal in one group, each shown on its own page,
// ABOUTME: with the selected ones accepted or dismissed together.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import {
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Field,
  Input,
  MIN_REASON_LENGTH,
  Spinner,
  Textarea,
  reasonHint,
  reasonShortfall,
  reasonTooShort,
} from '../ui'
import { Region } from './RedactionRegion'
import type { NormalizedBox } from './redactionCanvas'

interface GroupProposal extends NormalizedBox {
  id: string
  record_item: string
  original_filename: string
  page_number: number
  confidence: number
  rationale: string
}

interface GroupProposals {
  exemption_citation: string
  pattern_label: string
  total: number
  proposals: GroupProposal[]
}

interface Decided {
  decided: number
  not_decided: { id: string; detail: string }[]
}

/** Whether a proposal's page has been drawn for the person deciding it. */
type PageView = 'shown' | 'failed'

const PAGE_SIZE = 100
// Each acceptance opens the record's PDF, so a large selection goes in parts:
// no request runs long, and the person sees it moving.
const PART_SIZE = 20
// How much of the page to show above and below the box.
const CONTEXT = 0.06
const LETTER_RATIO = 11 / 8.5

/** The band of the page around the box, full width so the line reads whole. */
function PageStrip({
  proposal,
  failed,
  onView,
}: {
  proposal: GroupProposal
  failed: boolean
  onView: (view: PageView) => void
}) {
  const [ratio, setRatio] = useState(LETTER_RATIO)
  const top = Math.max(0, proposal.y0 - CONTEXT)
  const shown = Math.min(1, proposal.y1 + CONTEXT) - top
  if (failed) {
    return (
      <p className="rounded border border-line bg-surface-sunken p-3 text-sm text-danger-ink">
        This page could not be shown. Open the record to decide this one.
      </p>
    )
  }
  return (
    <span
      className="relative block w-full overflow-hidden rounded border border-line bg-surface-sunken"
      style={{ aspectRatio: 1 / (ratio * shown) }}
    >
      <span
        className="absolute inset-x-0 block"
        style={{ height: `${100 / shown}%`, top: `${(-100 * top) / shown}%` }}
      >
        <img
          loading="lazy"
          className="block h-full w-full"
          src={`/api/staff/record-items/${proposal.record_item}/preview-page/?page=${proposal.page_number}`}
          alt={`Page ${proposal.page_number} of ${proposal.original_filename}, around the proposed redaction`}
          onLoad={(event) => {
            const { naturalHeight, naturalWidth } = event.currentTarget
            if (naturalHeight && naturalWidth) setRatio(naturalHeight / naturalWidth)
            onView('shown')
          }}
          onError={() => onView('failed')}
        />
        <Region box={proposal} proposal />
      </span>
    </span>
  )
}

export function RedactionGroupReview({
  request,
  exemptionId,
  pattern,
  onClose,
}: {
  request: string
  exemptionId: number
  pattern: string
  onClose: () => void
}) {
  const qc = useQueryClient()
  const [limit, setLimit] = useState(PAGE_SIZE)
  const [picked, setPicked] = useState<string[]>([])
  const [note, setNote] = useState('')
  const [dismissing, setDismissing] = useState(false)
  const [reason, setReason] = useState('')
  const [progress, setProgress] = useState({ done: 0, of: 0 })
  const [views, setViews] = useState<Record<string, PageView>>({})
  const [problems, setProblems] = useState<Record<string, string>>({})

  const decide = useMutation({
    mutationFn: async ({ accept, ids }: { accept: boolean; ids: string[] }) => {
      const result: Decided = { decided: 0, not_decided: [] }
      setProblems({})
      setProgress({ done: 0, of: ids.length })
      for (let start = 0; start < ids.length; start += PART_SIZE) {
        const part = ids.slice(start, start + PART_SIZE)
        const answer = await api<Decided>('/api/staff/redaction-batches/decide-selected/', {
          method: 'POST',
          body: {
            request,
            proposal_ids: part,
            accept,
            ...(accept ? { explanation: note } : { reason }),
          },
        })
        result.decided += answer.decided
        result.not_decided.push(...answer.not_decided)
        setPicked((current) => current.filter((id) => !part.includes(id)))
        setProgress({ done: start + part.length, of: ids.length })
      }
      return result
    },
    onSuccess: (result) => {
      setProblems(Object.fromEntries(result.not_decided.map((row) => [row.id, row.detail])))
      setNote('')
      setReason('')
      setDismissing(false)
    },
    // Also after a failure: the parts sent before it were recorded.
    onSettled: () => Promise.all(
      [
        ['redaction-group-proposals', request],
        ['redaction-groups', request],
        ['record-items'],
        ['redactions'],
        ['record-redaction-advisory'],
        ['case-workspace-summary', request],
        ['case-closure-readiness', request],
      ].map((queryKey) => qc.invalidateQueries({ queryKey })),
    ),
  })

  // Read last, below the mutation, so each API literal keeps its own method.
  const list = useQuery({
    queryKey: ['redaction-group-proposals', request, exemptionId, pattern, limit],
    queryFn: () => api<GroupProposals>(
      `/api/staff/redaction-batches/proposals/?request=${encodeURIComponent(request)}&exemption_id=${exemptionId}&pattern=${encodeURIComponent(pattern)}&limit=${limit}`,
    ),
    placeholderData: keepPreviousData,
  })

  const back = <Button type="button" variant="secondary" onClick={onClose}>Back to all proposals</Button>
  if (list.isPending) return <Spinner label="Loading proposals…" />
  if (list.isError) return <Card title="Redaction proposals" actions={back}><ErrorNote error={list.error} /></Card>

  const { proposals, total, pattern_label: label, exemption_citation: citation } = list.data
  // Only what is on screen can be decided, whatever was picked before a refresh.
  // A page that could not be drawn is decided in its own record, never here.
  const selectable = proposals.filter((row) => views[row.id] !== 'failed')
  const selected = selectable.filter((row) => picked.includes(row.id)).map((row) => row.id)
  const allSelected = selectable.length > 0 && selected.length === selectable.length
  // Pages load as they are scrolled to. Nobody accepts or dismisses one unseen.
  const unseen = selected.filter((id) => views[id] !== 'shown').length
  const busy = decide.isPending
  const toggle = (id: string) =>
    setPicked((current) => (current.includes(id) ? current.filter((row) => row !== id) : [...current, id]))

  return (
    <Card title={`${label}: ${citation}`} actions={back}>
      <p className="mb-3 text-sm text-ink-muted">
        Each proposal is shown on its page, with the part to be redacted in blue. Select the ones you agree
        with and accept them together. To move a box or change its legal basis, open the record.
      </p>

      {proposals.length > 0 && (
        <div
          role="group"
          aria-label="Decide selected proposals"
          className="sticky top-0 z-10 -mx-5 mb-4 space-y-3 border-y border-line bg-surface-raised px-5 py-3"
        >
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm font-semibold text-ink">
              <input
                type="checkbox"
                checked={allSelected}
                disabled={busy || selectable.length === 0}
                onChange={() => setPicked(allSelected ? [] : selectable.map((row) => row.id))}
              />
              Select all {selectable.length}
            </label>
            {proposals.length < total && (
              <span className="text-sm text-ink-muted">Showing {proposals.length} of {total}</span>
            )}
            <span className="ml-auto text-sm text-ink-muted">{selected.length} selected</span>
            <Button
              type="button"
              disabled={busy || dismissing || selected.length === 0 || unseen > 0}
              onClick={() => decide.mutate({ accept: true, ids: selected })}
            >
              Accept selected
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy || dismissing || selected.length === 0 || unseen > 0}
              onClick={() => setDismissing(true)}
            >
              Dismiss selected
            </Button>
          </div>
          {unseen > 0 && !busy && (
            <p role="status" className="text-sm text-ink">
              {unseen} of the selected {unseen === 1 ? 'has' : 'have'} not been shown yet. Scroll through the
              list to load {unseen === 1 ? 'it' : 'them'}, then decide.
            </p>
          )}
          {selected.length > 0 && !dismissing && (
            <Field label="Note for all of them (optional)" hint="The requester sees this on the exemption log.">
              <Input
                maxLength={500}
                disabled={busy}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            </Field>
          )}
          {dismissing && (
            <div className="space-y-2">
              <Field label="Why dismiss them" hint={reasonHint('kept with each one')}>
                <Textarea
                  rows={2}
                  minLength={MIN_REASON_LENGTH}
                  maxLength={500}
                  disabled={busy}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              </Field>
              {reasonShortfall(reason) && (
                <p aria-live="polite" className="text-sm text-ink-muted">{reasonShortfall(reason)}</p>
              )}
              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  disabled={busy || reasonTooShort(reason) || selected.length === 0 || unseen > 0}
                  onClick={() => decide.mutate({ accept: false, ids: selected })}
                >
                  Dismiss {selected.length}
                </Button>
                <Button type="button" variant="ghost" disabled={busy} onClick={() => setDismissing(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      <div role="status" className="text-sm text-ink">
        {busy && <p className="mb-3">Working: {progress.done} of {progress.of} done…</p>}
        {decide.isSuccess && (
          <p className="mb-3">
            {decide.variables.accept ? 'Accepted' : 'Dismissed'} {decide.data.decided}.
            {decide.data.not_decided.length > 0
              && ` ${decide.data.not_decided.length} could not be decided; the reason is on each one still listed.`}
          </p>
        )}
      </div>
      {decide.isError && (
        <div className="mb-3">
          <ErrorNote error={decide.error} />
          {progress.done > 0 && (
            <p className="mt-1 text-sm text-ink">The first {progress.done} were recorded before this.</p>
          )}
        </div>
      )}

      {proposals.length === 0 ? (
        <EmptyState>No proposals are left in this group.</EmptyState>
      ) : (
        <ul className="space-y-4" aria-label="Proposals in this group">
          {proposals.map((row) => (
            <li
              key={row.id}
              className={`rounded-lg border p-3 ${selected.includes(row.id) ? 'border-flow bg-flow-soft' : 'border-line'}`}
            >
              <label className="block cursor-pointer space-y-2">
                <span className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <input
                    type="checkbox"
                    aria-label={`Select ${row.original_filename}, page ${row.page_number}: ${row.rationale}`}
                    checked={selected.includes(row.id)}
                    disabled={busy || views[row.id] === 'failed'}
                    onChange={() => toggle(row.id)}
                  />
                  <span className="min-w-0 break-all">{row.original_filename}, page {row.page_number}</span>
                </span>
                <PageStrip
                  proposal={row}
                  failed={views[row.id] === 'failed'}
                  onView={(view) => setViews((current) => ({ ...current, [row.id]: view }))}
                />
              </label>
              <div className="mt-2 flex flex-wrap items-baseline justify-between gap-3 text-sm">
                <p className="min-w-0 flex-1 text-ink">
                  {row.rationale}{' '}
                  <span className="text-ink-muted">{Math.round(row.confidence * 100)}% confidence</span>
                </p>
                <a
                  className="font-semibold text-accent underline-offset-2 hover:underline"
                  href={`/requests/${request}/redact?item=${row.record_item}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open record in a new tab
                </a>
              </div>
              {problems[row.id] && <p className="mt-2 text-sm text-danger-ink">Not decided: {problems[row.id]}</p>}
            </li>
          ))}
        </ul>
      )}
      {proposals.length < total && (
        <Button
          type="button"
          variant="secondary"
          className="mt-4"
          disabled={busy || list.isPlaceholderData}
          onClick={() => setLimit((value) => value + PAGE_SIZE)}
        >
          Show more
        </Button>
      )}
    </Card>
  )
}
