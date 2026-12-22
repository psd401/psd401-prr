// ABOUTME: The Vault search form's values: the officer's own edits over the defaults.
// ABOUTME: Edits are kept for this browser tab, so leaving the case never empties them.
import { useEffect, useRef, useState } from 'react'
import { useMe, VAULT_DRAFT_PREFIX } from '../api/auth'
import { proposedVaultQuery } from '../vaultQuery'

/** Vault's own limit, which the API enforces. */
export const VAULT_QUERY_LIMIT = 1000

export interface VaultSearchForm {
  terms: string
  searchScope: 'accounts' | 'entire_org'
  custodians: string
  startDate: string
  endDate: string
}

type VaultSearchEdits = Partial<VaultSearchForm>

interface CountedSearch {
  id: string
  terms: string
  search_scope: 'accounts' | 'entire_org'
  custodian_emails: string[]
  date_range_start: string | null
  date_range_end: string | null
}

interface IntentProposal {
  required_search_terms?: string[]
  search_terms?: string[]
  custodians?: string[]
  date_range?: { start?: string | null; end?: string | null }
}

export function splitCustodians(text: string) {
  return text.split(/[\s,;]+/).filter(Boolean)
}

function draftKey(username: string | undefined, number: string) {
  return `${VAULT_DRAFT_PREFIX}${username ?? 'anonymous'}:${number}`
}

function readDraft(key: string): VaultSearchEdits {
  const draft: VaultSearchEdits = {}
  try {
    const stored: unknown = JSON.parse(sessionStorage.getItem(key) ?? '{}')
    if (typeof stored !== 'object' || stored === null) return draft
    const values = stored as Record<string, unknown>
    for (const field of ['terms', 'custodians', 'startDate', 'endDate'] as const) {
      const value = values[field]
      if (typeof value === 'string') draft[field] = value
    }
    if (values.searchScope === 'accounts' || values.searchScope === 'entire_org') {
      draft.searchScope = values.searchScope
    }
  } catch {
    // An unreadable draft is no draft; the defaults still fill the form.
  }
  return draft
}

/** Whether this officer left search edits on this case that are not counted yet. */
export function useHasVaultDraft(number: string) {
  const key = draftKey(useMe().data?.username, number)
  const [kept] = useState(() => Object.keys(readDraft(key)).length > 0)
  return kept
}

function countedForm(count: CountedSearch): VaultSearchForm {
  return {
    terms: count.terms,
    searchScope: count.search_scope,
    custodians: count.custodian_emails.join('\n'),
    startDate: count.date_range_start ?? '',
    endDate: count.date_range_end ?? '',
  }
}

// Responsive records are those in existence when the request was received, so
// the receipt date is the end date the officer would otherwise retype on every
// case. It is a starting point, not a rule the server enforces. The AI's
// proposed end date wins when it is earlier; a later one is held to receipt.
function proposedForm(proposal: IntentProposal | undefined, receiptDate: string): VaultSearchForm {
  const proposedEnd = proposal?.date_range?.end ?? ''
  return {
    terms: proposedVaultQuery(proposal?.required_search_terms, proposal?.search_terms),
    searchScope: 'accounts',
    custodians: (proposal?.custodians ?? []).join('\n'),
    startDate: proposal?.date_range?.start ?? '',
    endDate: proposedEnd && proposedEnd < receiptDate ? proposedEnd : receiptDate,
  }
}

/** Whether two forms ask Vault for the same search. */
function sameSearch(a: VaultSearchForm, b: VaultSearchForm) {
  const accounts = (form: VaultSearchForm) => form.searchScope === 'entire_org'
    ? ''
    : splitCustodians(form.custodians.toLowerCase()).join('\n')
  return a.terms.trim() === b.terms.trim()
    && a.searchScope === b.searchScope
    && accounts(a) === accounts(b)
    && a.startDate === b.startDate
    && a.endDate === b.endDate
}

/**
 * Defaults (the latest count, else the AI reading and the receipt date) fill
 * only what the officer has not changed. An edit, including clearing a field,
 * therefore survives a reading or an automatic count that arrives later.
 */
export function useVaultSearchForm({
  number,
  latestCount,
  proposal,
  receiptDate,
}: {
  number: string
  latestCount: CountedSearch | null | undefined
  proposal: IntentProposal | undefined
  receiptDate: string
}) {
  const key = draftKey(useMe().data?.username, number)
  const [edits, setEdits] = useState<VaultSearchEdits>(() => readDraft(key))
  const defaults = latestCount ? countedForm(latestCount) : proposedForm(proposal, receiptDate)
  const form: VaultSearchForm = { ...defaults, ...edits }

  function save(next: VaultSearchEdits) {
    setEdits(next)
    if (Object.keys(next).length > 0) sessionStorage.setItem(key, JSON.stringify(next))
    else sessionStorage.removeItem(key)
  }

  function edit(change: VaultSearchEdits) {
    // Edits to a counted search keep all of it, so a newer automatic count
    // cannot swap the accounts or dates under the officer's own terms.
    if (latestCount) {
      save({ ...form, ...change })
      return
    }
    const next = { ...edits, ...change }
    // Accounts mean nothing without their scope, so the two are kept together.
    if (change.custodians !== undefined) next.searchScope = form.searchScope
    if (change.searchScope && form.custodians) next.custodians = form.custodians
    save(next)
  }

  // Once these exact edits are the counted search they are no longer a draft.
  // Checked once per count, not per keystroke, so typing is never tidied away.
  const checkedCount = useRef<string | null>(null)
  useEffect(() => {
    if (!latestCount || checkedCount.current === latestCount.id) return
    checkedCount.current = latestCount.id
    if (Object.keys(edits).length > 0 && sameSearch(form, defaults)) save({})
  })

  return {
    form,
    edit,
    /** The form differs from what it would show without the officer's edits. */
    edited: Object.keys(edits).length > 0 && !sameSearch(form, defaults),
    discard: () => save({}),
  }
}
