// ABOUTME: The last release step: once the final installment is delivered, send
// ABOUTME: the closure letter, which closes the request as fulfilled when it arrives.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import { TERMINAL_STATUSES } from '../caseStatus'
import { Button, ErrorNote, Field, Modal, Textarea } from '../ui'

interface BatchOutcome {
  succeeded: { request_number: string; correspondence_id: string }[]
  failed: { request_number: string; detail: string }[]
}

/** Delivery still in flight: the letter would be refused, so wait for it. */
const DELIVERY_BLOCKERS = ['undelivered_release_notices', 'pending_failed_deliveries']
const MIN_SUMMARY = 20

export function ClosureLetterStep({
  requestNumber,
  recordCount,
  installmentCount,
}: {
  requestNumber: string
  recordCount: number
  installmentCount: number
}) {
  const qc = useQueryClient()
  const [writing, setWriting] = useState(false)
  const [summary, setSummary] = useState('')
  const [draftId, setDraftId] = useState('')
  const [sent, setSent] = useState(false)
  const workspace = useQuery({
    queryKey: ['case-workspace-summary', requestNumber],
    queryFn: () => api<{ legal_status: string }>(
      `/api/staff/requests/${requestNumber}/workspace-summary/`,
      { fetchAllPages: false },
    ),
  })
  const readiness = useQuery({
    queryKey: ['case-closure-readiness', requestNumber],
    queryFn: () => api<{ blockers: { code: string; label: string }[] }>(
      `/api/staff/requests/${requestNumber}/closure-readiness/`,
      { fetchAllPages: false },
    ),
    refetchInterval: (query) => (
      query.state.data?.blockers.some((row) => DELIVERY_BLOCKERS.includes(row.code)) ? 10_000 : false
    ),
  })
  const send = useMutation({
    mutationFn: async () => {
      // A failed send leaves its draft; trying again sends that draft.
      let id = draftId
      if (!id) {
        const drafts = await api<BatchOutcome>('/api/staff/correspondence/batch/closure-drafts/', {
          method: 'POST',
          body: {
            request_numbers: [requestNumber],
            kind: 'completion_closure',
            production_summary: summary.trim(),
            confirmed: true,
          },
        })
        id = drafts.succeeded[0]?.correspondence_id ?? ''
        if (!id) throw new Error(drafts.failed[0]?.detail ?? 'The closure letter could not be written.')
        setDraftId(id)
      }
      const outcome = await api<BatchOutcome>('/api/staff/correspondence/batch/approve-and-send/', {
        method: 'POST',
        body: { correspondence_ids: [id], confirmed: true },
      })
      if (outcome.succeeded.length === 0) {
        throw new Error(outcome.failed[0]?.detail ?? 'The closure letter was not sent.')
      }
    },
    onSuccess: async () => {
      setWriting(false)
      setSent(true)
      await qc.invalidateQueries({ queryKey: ['case-closure-readiness', requestNumber] })
      await qc.invalidateQueries({ queryKey: ['case-workspace-summary', requestNumber] })
    },
  })
  if (!workspace.data || TERMINAL_STATUSES.has(workspace.data.legal_status)) return null
  const blockers = readiness.data?.blockers ?? []
  const delivering = blockers.some((row) => DELIVERY_BLOCKERS.includes(row.code))
  const others = blockers.filter((row) => !DELIVERY_BLOCKERS.includes(row.code))
  return (
    <li>
      <p className="font-heading text-sm font-semibold text-ink">Closure letter</p>
      {sent ? (
        <p className="mt-1 text-sm text-ink" role="status">
          The closure letter is on its way. The request closes as fulfilled when it is delivered.
        </p>
      ) : (
        <>
          <p className="mt-1 text-sm text-ink-muted">
            The final installment is released. The closure letter tells the requester the response is
            complete, and closes the request when it is delivered.
          </p>
          {delivering && (
            <p className="mt-1 text-sm font-semibold text-warning-ink">
              Waiting for earlier messages to the requester to be delivered.
            </p>
          )}
          {others.length > 0 && (
            <p className="mt-1 text-sm font-semibold text-warning-ink">
              Still open on this request: {others.map((row) => row.label.toLowerCase()).join('; ')}.
            </p>
          )}
          <Button
            type="button"
            className="mt-2"
            disabled={!readiness.data || delivering}
            onClick={() => {
              send.reset()
              if (!summary) {
                setSummary(
                  `The District produced ${recordCount} record${recordCount === 1 ? '' : 's'} in `
                  + `${installmentCount} installment${installmentCount === 1 ? '' : 's'}.`,
                )
              }
              setWriting(true)
            }}
          >
            Send closure letter…
          </Button>
        </>
      )}
      <Modal open={writing} title="Send closure letter" onClose={() => setWriting(false)}>
        <form
          className="space-y-4"
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            send.mutate()
          }}
        >
          <Field
            label="What the District produced"
            hint={draftId
              ? 'The letter is already written with this sentence. Edit it from Messages if it needs changing.'
              : 'This sentence goes into the District’s completion letter, which says the request is closed as fulfilled.'}
          >
            <Textarea
              rows={4}
              value={summary}
              readOnly={draftId !== ''}
              onChange={(event) => setSummary(event.target.value)}
              required
            />
          </Field>
          {send.isError && <ErrorNote error={send.error} />}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setWriting(false)}>Cancel</Button>
            <Button type="submit" disabled={send.isPending || summary.trim().length < MIN_SUMMARY}>
              {send.isPending ? 'Sending…' : 'Send letter and close'}
            </Button>
          </div>
        </form>
      </Modal>
    </li>
  )
}
