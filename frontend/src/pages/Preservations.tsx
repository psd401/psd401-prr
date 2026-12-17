// ABOUTME: Footage preservation holds screen — the retention race dashboard.
// ABOUTME: Cards per Aware bookmark hold: cameras, exclusions, confirmation, auto-release.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { api, unwrap, type Page } from '../api/client'
import type { StaffRole } from '../api/auth'
import { preservationStateLabel, preservationStateTone } from '../preservationStatus'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Field,
  Input,
  MIN_REASON_LENGTH,
  Modal,
  Spinner,
  Table,
  Textarea,
  reasonHint,
  reasonShortfall,
  reasonTooShort,
  useToast,
} from '../ui'
import { formatDay } from '../date'

interface CameraHold {
  id: number
  camera_id: string
  camera_name: string
  site: string
  clip_id: string | null
  state: string
  error: string
  coverage_fraction: number | null
  coverage_note: string
  excluded_at: string | null
  excluded_by: string | null
  exclusion_reason: string
}

interface Preservation {
  id: number
  request_number: string
  state: string
  window_start: string
  window_end: string
  detected_dates_note: string
  site_codes: string[]
  site_resolution: string
  held_count: number
  camera_holds: CameraHold[]
  confirmation_text: string | null
  request_closed: boolean
  /** Server-computed: when the automatic release lets the footage go (or
   * retries unconfirmed deletes); null while it will not. */
  release_eligible_at: string | null
  /** Server-computed: narrowed to specific sites and not released. */
  widenable: boolean
  released_at: string | null
  released_by: string | null
  release_reason: string
}

const PRESERVATION_STATES = [
  'pending',
  'held',
  'partial',
  'manual',
  'no_cameras',
  'expired',
  'released',
] as const

/** Widen and exclude reasons are capped at 500 on the server. */
const MAX_REASON_LENGTH = 500

// Exclusion narrows a live hold. A released hold has nothing left to narrow,
// and an expired one never bookmarked anything; the server does not check
// this, so the UI must not offer it.
const FINISHED_PRESERVATION_STATES = new Set(['released', 'expired'])
const FINISHED_CAMERA_STATES = new Set(['released', 'release_failed'])

function excludable(preservation: Preservation, hold: CameraHold) {
  return !hold.excluded_at
    && !FINISHED_CAMERA_STATES.has(hold.state)
    && !FINISHED_PRESERVATION_STATES.has(preservation.state)
}

// A hand-made Aware bookmark can stand in for a camera the automatic hold
// could not bookmark (triage.record_bookmark checks the same conditions).
const RECORDABLE_PRESERVATION_STATES = new Set(['partial', 'manual'])
const RECORDABLE_CAMERA_STATES = new Set(['failed', 'pending'])
/** triage.BOOKMARK_REASON_MAX_LENGTH */
const MAX_BOOKMARK_REASON_LENGTH = 300

function recordable(preservation: Preservation, hold: CameraHold) {
  return !hold.excluded_at
    && !hold.clip_id
    && RECORDABLE_CAMERA_STATES.has(hold.state)
    && RECORDABLE_PRESERVATION_STATES.has(preservation.state)
}

/** A release already ran but some Aware bookmarks may still exist. */
function hasReleaseFailures(preservation: Preservation) {
  return preservation.camera_holds.some((h) => h.state === 'release_failed')
}

// Holds the automatic release can still let go of (triage.RELEASABLE_PRESERVATION_STATES).
const RELEASABLE_STATES = new Set(['held', 'partial'])

/** When the footage is let go: release is automatic, never a click. */
function releaseNote(preservation: Preservation) {
  if (preservation.state === 'released') {
    return hasReleaseFailures(preservation) ? 'Release retrying' : null
  }
  if (!RELEASABLE_STATES.has(preservation.state)) return null
  if (preservation.release_eligible_at) {
    return `Releases automatically on ${preservation.release_eligible_at.slice(0, 10)}`
  }
  return preservation.request_closed ? null : 'Releases automatically after the request closes'
}

/** Filter buttons use the badge label up to its "— detail" suffix. */
function filterLabel(state: string) {
  return preservationStateLabel(state).split(' — ')[0]
}

function StateBadge({ state }: { state: string }) {
  return <Badge tone={preservationStateTone(state)}>{preservationStateLabel(state)}</Badge>
}

interface ExcludeTarget {
  preservationId: number
  requestNumber: string
  hold: CameraHold
}

function coverageLabel(fraction: number | null) {
  return fraction === null ? '—' : `${Math.round(fraction * 100)}%`
}

/** How long the "Copied" note stays before the live region clears. */
const COPIED_RESET_MS = 3000

/** Text a Records Officer may paste into a letter. Copy only: never sent. */
function ConfirmationText({ text }: { text: string }) {
  const toast = useToast()
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(false), COPIED_RESET_MS)
    return () => window.clearTimeout(timer)
  }, [copied])

  async function copy() {
    try {
      if (!navigator.clipboard) throw new Error('Clipboard API unavailable')
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      toast('error', 'Copy failed — select the text and copy it by hand.')
    }
  }

  return (
    <div className="mb-4 rounded-md border border-line bg-surface-sunken px-3 py-2">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-ink">{text}</p>
        <div className="flex items-center gap-2">
          {/* Always mounted so screen readers hear the change. */}
          <span role="status" aria-live="polite" className="text-xs text-ink-muted">
            {copied ? 'Copied' : ''}
          </span>
          <Button type="button" variant="ghost" onClick={copy} aria-label="Copy confirmation">
            Copy
          </Button>
        </div>
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        For correspondence you write. This text is never sent automatically.
      </p>
    </div>
  )
}

/** Records Officer controls in a preservation card's header. */
function HoldActions({
  preservation,
  onWiden,
}: {
  preservation: Preservation
  onWiden: () => void
}) {
  // Accessible names carry the request number: the all-preservations list
  // shows many cards, and identical names make the buttons indistinguishable.
  return (
    <>
      {preservation.widenable && (
        <Button
          variant="ghost"
          onClick={onWiden}
          aria-label={`Widen to district-wide — ${preservation.request_number}`}
        >
          Widen to district-wide
        </Button>
      )}
    </>
  )
}

/**
 * Widen a site-narrowed hold to every camera in the district. Used when the
 * site the requester named turns out to be wrong or unknown.
 */
function WidenDialog({
  preservation,
  pending,
  error,
  onClose,
  onSubmit,
}: {
  preservation: Preservation
  pending: boolean
  error: unknown
  onClose: () => void
  onSubmit: (reason: string) => void
}) {
  const [reason, setReason] = useState('')

  function submit(e: FormEvent) {
    e.preventDefault()
    if (pending || reasonTooShort(reason)) return
    onSubmit(reason)
  }

  return (
    <Modal
      open
      title={`Widen preservation for ${preservation.request_number}`}
      onClose={onClose}
      dismissible={!pending}
    >
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-ink-muted">
          This hold covers only the sites named in the request. Widening it
          bookmarks every camera in the district for the same window.
        </p>
        <Field
          label="Reason"
          hint={reasonHint('say why the named sites may not cover the footage')}
        >
          <Textarea
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            minLength={MIN_REASON_LENGTH}
            maxLength={MAX_REASON_LENGTH}
            required
          />
        </Field>
        {reasonShortfall(reason) && (
          <p aria-live="polite" className="text-sm text-ink-muted">{reasonShortfall(reason)}</p>
        )}
        {error != null && <ErrorNote error={error} />}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose} disabled={pending}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending || reasonTooShort(reason)}>
            {pending ? 'Widening…' : 'Widen hold'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

/** Drop one camera from a live hold. A human reason lands in the audit trail. */
function ExcludeDialog({
  hold,
  pending,
  error,
  onClose,
  onSubmit,
}: {
  hold: CameraHold
  pending: boolean
  error: unknown
  onClose: () => void
  onSubmit: (reason: string) => void
}) {
  const [reason, setReason] = useState('')

  function submit(e: FormEvent) {
    e.preventDefault()
    if (pending || reasonTooShort(reason)) return
    onSubmit(reason)
  }

  return (
    <Modal open title={`Exclude ${hold.camera_name}`} onClose={onClose} dismissible={!pending}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-ink-muted">
          Camera <span className="font-heading font-bold">{hold.camera_name}</span> at{' '}
          {hold.site} will be excluded from this preservation hold.
        </p>
        <Field label="Reason" hint={reasonHint('recorded in the audit trail')}>
          <Textarea
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            minLength={MIN_REASON_LENGTH}
            maxLength={MAX_REASON_LENGTH}
            required
          />
        </Field>
        {reasonShortfall(reason) && (
          <p aria-live="polite" className="text-sm text-ink-muted">{reasonShortfall(reason)}</p>
        )}
        {error != null && <ErrorNote error={error} />}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose} disabled={pending}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending || reasonTooShort(reason)}>
            {pending ? 'Excluding…' : 'Exclude camera'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

/** Record a bookmark someone made by hand in Aware as this camera's hold.
 * The server reads it back from Aware before saving it. */
function RecordBookmarkDialog({
  hold,
  pending,
  error,
  onClose,
  onSubmit,
}: {
  hold: CameraHold
  pending: boolean
  error: unknown
  onClose: () => void
  onSubmit: (bookmarkId: string, reason: string) => void
}) {
  const [bookmarkId, setBookmarkId] = useState('')
  const [reason, setReason] = useState('')
  const blocked = pending || !bookmarkId.trim() || reasonTooShort(reason)

  function submit(e: FormEvent) {
    e.preventDefault()
    if (blocked) return
    onSubmit(bookmarkId.trim(), reason)
  }

  return (
    <Modal open title={`Record bookmark for ${hold.camera_name}`} onClose={onClose} dismissible={!pending}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-ink-muted">
          Use this when someone made the Aware bookmark for{' '}
          <span className="font-heading font-bold">{hold.camera_name}</span> by hand. The
          bookmark is checked in Aware before it is saved, and it is deleted with the rest
          of the hold when the hold is released.
        </p>
        <Field label="Aware bookmark id">
          <Input
            value={bookmarkId}
            onChange={(e) => setBookmarkId(e.target.value)}
            maxLength={100}
            required
          />
        </Field>
        <Field label="Reason" hint={reasonHint('recorded in the audit trail')}>
          <Textarea
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            minLength={MIN_REASON_LENGTH}
            maxLength={MAX_BOOKMARK_REASON_LENGTH}
            required
          />
        </Field>
        {reasonShortfall(reason) && (
          <p aria-live="polite" className="text-sm text-ink-muted">{reasonShortfall(reason)}</p>
        )}
        {error != null && <ErrorNote error={error} />}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose} disabled={pending}>
            Cancel
          </Button>
          <Button type="submit" disabled={blocked}>
            {pending ? 'Recording…' : 'Record bookmark'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

export function Preservations({
  roles,
  requestNumber,
}: {
  roles: StaffRole[]
  requestNumber?: string
}) {
  const qc = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const canExclude = roles.includes('records_officer')
  const toast = useToast()
  const activeStateFilter = searchParams.get('preservation_state') ?? ''
  // Only Records Officer buttons set these, so a set target implies canExclude.
  const [excluding, setExcluding] = useState<ExcludeTarget | null>(null)
  const [widening, setWidening] = useState<Preservation | null>(null)
  const [recording, setRecording] = useState<ExcludeTarget | null>(null)

  const list = useQuery({
    queryKey: ['preservations', requestNumber ?? 'all', activeStateFilter],
    queryFn: () => {
      const params = new URLSearchParams()
      if (requestNumber) params.set('request', requestNumber)
      if (activeStateFilter) params.set('state', activeStateFilter)
      const query = params.toString()
      return (
      api<Page<Preservation> | Preservation[]>(
          `/api/staff/preservations/${query ? `?${query}` : ''}`,
        )
      )
    },
  })

  // The request detail card shows the hold state and confirmation text too;
  // leaving it cached would keep saying "Held" after a release.
  function refreshAfterChange(requestNumber: string) {
    qc.invalidateQueries({ queryKey: ['preservations'] })
    qc.invalidateQueries({ queryKey: ['request', requestNumber] })
  }

  const exclude = useMutation({
    mutationFn: ({ preservationId, holdId, reason }: { preservationId: number; requestNumber: string; holdId: number; reason: string }) =>
      api<CameraHold>(`/api/staff/preservations/${preservationId}/exclude-camera/`, {
        method: 'POST',
        body: { camera_hold_id: holdId, reason },
      }),
    onSuccess: (_hold, { requestNumber }) => {
      refreshAfterChange(requestNumber)
      toast('success', 'Camera excluded from preservation hold.')
      closeExclude()
    },
  })

  const recordBookmark = useMutation({
    mutationFn: ({ preservationId, holdId, bookmarkId, reason }: { preservationId: number; requestNumber: string; holdId: number; bookmarkId: string; reason: string }) =>
      api<CameraHold>(`/api/staff/preservations/${preservationId}/record-bookmark/`, {
        method: 'POST',
        body: { camera_hold_id: holdId, bookmark_id: bookmarkId, reason },
      }),
    onSuccess: (_hold, { requestNumber }) => {
      refreshAfterChange(requestNumber)
      toast('success', 'Bookmark recorded for this camera.')
      closeRecord()
    },
  })

  function openRecord(preservationId: number, requestNumber: string, hold: CameraHold) {
    recordBookmark.reset()
    setRecording({ preservationId, requestNumber, hold })
  }

  function closeRecord() {
    setRecording(null)
    recordBookmark.reset()
  }

  const widen = useMutation({
    mutationFn: ({ preservationId, reason }: { preservationId: number; requestNumber: string; reason: string }) =>
      api<Preservation>(`/api/staff/preservations/${preservationId}/widen/`, {
        method: 'POST',
        body: { reason },
      }),
    onSuccess: (_preservation, { requestNumber }) => {
      refreshAfterChange(requestNumber)
      toast('success', 'Preservation hold widened to district-wide.')
      closeWiden()
    },
  })

  function openWiden(preservation: Preservation) {
    widen.reset()
    setWidening(preservation)
  }

  function closeWiden() {
    setWidening(null)
    widen.reset()
  }

  function openExclude(preservationId: number, requestNumber: string, hold: CameraHold) {
    exclude.reset()
    setExcluding({ preservationId, requestNumber, hold })
  }

  function closeExclude() {
    setExcluding(null)
    exclude.reset()
  }

  function changeStateFilter(value: string) {
    setSearchParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set('preservation_state', value)
      else next.delete('preservation_state')
      return next
    })
  }

  if (list.isPending) return <Spinner />
  if (list.isError) return <ErrorNote error={list.error} />

  const rows = unwrap(list.data)

  return (
    <>

      <div
        role="group"
        aria-label="Preservation state filters"
        className="mb-6 flex flex-wrap gap-2"
      >
        <Button
          variant={activeStateFilter === '' ? 'primary' : 'ghost'}
          onClick={() => changeStateFilter('')}
          aria-pressed={activeStateFilter === ''}
        >
          All
        </Button>
        {PRESERVATION_STATES.map((s) => (
          <Button
            key={s}
            variant={activeStateFilter === s ? 'primary' : 'ghost'}
            onClick={() => changeStateFilter(s)}
            aria-pressed={activeStateFilter === s}
          >
            {filterLabel(s)}
          </Button>
        ))}
      </div>

      {rows.length === 0 ? (
        <EmptyState>No preservations match this filter.</EmptyState>
      ) : (
        <div className="space-y-6">
          {rows.map((p) => (
            <Card key={p.id}>
              <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="font-heading text-lg font-bold text-ink">
                    Footage preservation
                  </h3>
                  <p className="mt-1 text-sm text-ink-muted">
                    {p.window_start} → {p.window_end}
                  </p>
                  {p.site_resolution && (
                    <p className="mt-1 text-sm text-ink-muted">{p.site_resolution}</p>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StateBadge state={p.state} />
                  {canExclude && (
                    <HoldActions preservation={p} onWiden={() => openWiden(p)} />
                  )}
                </div>
              </div>

              {p.confirmation_text && <ConfirmationText text={p.confirmation_text} />}

              {releaseNote(p) && (
                <p className="mb-4 text-sm text-ink-muted">{releaseNote(p)}</p>
              )}

              {p.released_at && (
                <p className="mb-4 text-sm text-ink-muted">
                  Released {p.released_at.slice(0, 10)}
                  {p.released_by && <> by {p.released_by}</>}
                  {p.release_reason && <> — {p.release_reason}</>}
                </p>
              )}

              {p.detected_dates_note && (
                <p className="mb-4 rounded-md border border-line bg-surface-sunken px-3 py-2 text-sm text-ink-muted">
                  {p.detected_dates_note}
                </p>
              )}

              <p className="mb-2 font-heading text-xs font-bold uppercase tracking-wide text-ink-muted">
                Cameras ({p.camera_holds.length})
              </p>

              {p.camera_holds.length === 0 ? (
                <EmptyState>No camera holds recorded.</EmptyState>
              ) : (
                <Table
                  columns={[
                    {
                      header: 'Camera',
                      cell: (h: CameraHold) => <span className="font-heading font-bold">{h.camera_name}</span>,
                    },
                    { header: 'Site', cell: (h: CameraHold) => h.site },
                    { header: 'State', cell: (h: CameraHold) => <StateBadge state={h.state} /> },
                    {
                      header: 'Aware bookmark',
                      cell: (h: CameraHold) =>
                        h.clip_id ? h.clip_id : <span className="text-ink-muted">—</span>,
                    },
                    {
                      header: 'Coverage',
                      cell: (h: CameraHold) => (
                        <span className="block max-w-xs text-xs">
                          <span>{coverageLabel(h.coverage_fraction)}</span>
                          {h.coverage_note && (
                            <span className="block text-ink-muted">{h.coverage_note}</span>
                          )}
                        </span>
                      ),
                    },
                    {
                      header: 'Error',
                      cell: (h: CameraHold) =>
                        h.error ? (
                          <span className="text-danger-ink">{h.error}</span>
                        ) : (
                          <span className="text-ink-muted">—</span>
                        ),
                    },
                    {
                      header: 'Excluded',
                      cell: (h: CameraHold) =>
                        h.excluded_at ? (
                          <span className="block max-w-xs text-xs text-ink-muted">
                            {formatDay(h.excluded_at)} by {h.excluded_by ?? '—'}
                            {h.exclusion_reason && <> — {h.exclusion_reason}</>}
                          </span>
                        ) : (
                          <span className="text-ink-muted">—</span>
                        ),
                    },
                    {
                      header: '',
                      align: 'right',
                      cell: (h: CameraHold) =>
                        !canExclude ? null : (
                          <span className="flex justify-end gap-1">
                            {recordable(p, h) && (
                              <Button variant="ghost" onClick={() => openRecord(p.id, p.request_number, h)}>
                                Record bookmark
                              </Button>
                            )}
                            {excludable(p, h) && (
                              <Button variant="ghost" onClick={() => openExclude(p.id, p.request_number, h)}>
                                Exclude
                              </Button>
                            )}
                          </span>
                        ),
                    },
                  ]}
                  rows={p.camera_holds}
                  rowKey={(h) => h.id}
                />
              )}

              <p className="mt-3 text-xs text-ink-muted">
                Exclusions are logged with your name and reason; automatic releases are logged too — RCW 42.56 audit trail.
              </p>
            </Card>
          ))}
        </div>
      )}

      {excluding && (
        <ExcludeDialog
          hold={excluding.hold}
          pending={exclude.isPending}
          error={exclude.error}
          onClose={closeExclude}
          onSubmit={(excludeReason) =>
            exclude.mutate({
              preservationId: excluding.preservationId,
              requestNumber: excluding.requestNumber,
              holdId: excluding.hold.id,
              reason: excludeReason,
            })
          }
        />
      )}

      {recording && (
        <RecordBookmarkDialog
          hold={recording.hold}
          pending={recordBookmark.isPending}
          error={recordBookmark.error}
          onClose={closeRecord}
          onSubmit={(bookmarkId, recordReason) =>
            recordBookmark.mutate({
              preservationId: recording.preservationId,
              requestNumber: recording.requestNumber,
              holdId: recording.hold.id,
              bookmarkId,
              reason: recordReason,
            })
          }
        />
      )}

      {widening && (
        <WidenDialog
          preservation={widening}
          pending={widen.isPending}
          error={widen.error}
          onClose={closeWiden}
          onSubmit={(widenReason) =>
            widen.mutate({
              preservationId: widening.id,
              requestNumber: widening.request_number,
              reason: widenReason,
            })
          }
        />
      )}
    </>
  )
}
