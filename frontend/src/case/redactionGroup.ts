// ABOUTME: How the address bar names an open redaction proposal group, so the Redact
// ABOUTME: stage, the Records page, and the browser's Back button agree on it.
interface GroupKey {
  exemption_id: number
  pattern: string
}

export const groupParam = (group: GroupKey) => `${group.exemption_id}:${group.pattern}`

/** The group a `?group=` value names, or null when it names none. */
export function parseGroupParam(value: string | null): GroupKey | null {
  const match = /^(\d+):(\w+)$/.exec(value ?? '')
  return match ? { exemption_id: Number(match[1]), pattern: match[2]! } : null
}

export const redactionGroupPath = (request: string, group: GroupKey) =>
  `/requests/${encodeURIComponent(request)}/redact?group=${groupParam(group)}`
