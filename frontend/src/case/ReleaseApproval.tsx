// ABOUTME: Ask another Records Officer to approve one prepared package, and
// ABOUTME: show where that request stands. Asking is optional; once asked, the package is held.
import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import { formatDay } from '../date'
import { Button, ErrorNote, Field, Modal, Textarea } from '../ui'
import { releaseHeld, type ReleaseApprovalStatus } from './releaseApproval'

interface PackageForApproval {
  id: number
  request_number: string
  sequence: number
  item_count: number
  package_prepared_at: string | null
  release_approval?: ReleaseApprovalStatus | null
}

function StatusNote({ approval }: { approval: ReleaseApprovalStatus }) {
  if (approval.state === 'approved') {
    return (
      <p className="text-sm font-semibold text-success-ink" role="status">
        Approved by {approval.decided_by} on {formatDay(approval.decided_at)}. You can release it now.
      </p>
    )
  }
  if (approval.state === 'waiting') {
    return (
      <div className="text-sm text-ink" role="status">
        <p className="font-semibold text-warning-ink">
          Waiting for approval from {approval.waiting_on.join(' or ') || 'a release approver'}.
        </p>
        <p className="mt-1 text-ink-muted">
          {approval.requested_by} asked on {formatDay(approval.requested_at)}. The package can’t be
          released until it is approved.
        </p>
        {approval.can_answer && (
          <Link className="mt-1 inline-block font-semibold text-accent underline-offset-2 hover:underline" to="/decisions">
            Approve or send back
          </Link>
        )}
      </div>
    )
  }
  if (approval.state === 'sent_back') {
    return (
      <div className="text-sm text-ink" role="status">
        <p className="font-semibold text-warning-ink">
          Sent back by {approval.decided_by} on {formatDay(approval.decided_at)}.
        </p>
        <p className="mt-1 whitespace-pre-wrap">{approval.reason}</p>
      </div>
    )
  }
  return (
    <p className="text-sm font-semibold text-warning-ink" role="status">
      This package changed after it was approved. Ask for approval again before releasing it.
    </p>
  )
}

export function ReleaseApproval({
  installment,
  onChanged,
}: {
  installment: PackageForApproval
  onChanged: () => Promise<void>
}) {
  const [asking, setAsking] = useState(false)
  const [note, setNote] = useState('')
  const [isFinal, setIsFinal] = useState(false)
  const approval = installment.release_approval
  const ask = useMutation({
    mutationFn: () => api('/api/staff/decision-batches/', {
      method: 'POST',
      body: {
        kind: 'release',
        payload: { installment_id: installment.id, is_final: isFinal },
        evidence_summary: note.trim() || 'No note was added.',
      },
    }),
    onSuccess: async () => {
      setAsking(false)
      setNote('')
      await onChanged()
    },
  })
  const canAsk = installment.package_prepared_at !== null
    && (!approval || (releaseHeld(approval) && approval.state !== 'waiting'))
  return (
    <div className="mt-2 space-y-2">
      {approval && <StatusNote approval={approval} />}
      {canAsk && (
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            ask.reset()
            setIsFinal(approval?.is_final ?? false)
            setAsking(true)
          }}
        >
          {approval ? 'Ask for approval again' : 'Ask for approval first'}
        </Button>
      )}
      <Modal open={asking} title="Ask for approval" onClose={() => setAsking(false)}>
        <form
          className="space-y-4"
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            ask.mutate()
          }}
        >
          <p className="text-sm text-ink">
            The release approvers get an email asking them to approve installment{' '}
            {installment.sequence} ({installment.item_count} record{installment.item_count === 1 ? '' : 's'}).
            It can’t be released until one of them approves. You then release it yourself.
          </p>
          <label className="flex items-start gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={isFinal}
              onChange={(event) => setIsFinal(event.target.checked)}
            />
            <span>This is the final installment. The closure letter follows it.</span>
          </label>
          <Field label="Note for the approver (optional)">
            <Textarea rows={3} maxLength={4000} value={note} onChange={(event) => setNote(event.target.value)} />
          </Field>
          {ask.isError && <ErrorNote error={ask.error} />}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setAsking(false)}>Cancel</Button>
            <Button type="submit" disabled={ask.isPending}>
              {ask.isPending ? 'Asking…' : 'Ask for approval'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
