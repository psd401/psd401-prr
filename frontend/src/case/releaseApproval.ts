// ABOUTME: The approval asked for on one release package, as the installment API reports it.

export interface ReleaseApprovalStatus {
  state: 'waiting' | 'approved' | 'sent_back' | 'outdated'
  is_final: boolean
  note: string
  requested_by: string
  requested_at: string
  waiting_on: string[]
  decided_by: string | null
  decided_at: string | null
  reason: string
  can_answer: boolean
}

/** Whether a requested approval still stops the release. */
export function releaseHeld(approval?: ReleaseApprovalStatus | null): boolean {
  return Boolean(approval) && approval?.state !== 'approved'
}
