// ABOUTME: Find a district staff member by name and pick their email address,
// ABOUTME: from the district directory (Google's staff list plus people we know).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'
import { api } from '../api/client'

export interface DistrictPerson {
  email: string
  name: string
  title: string
  department: string
}

interface DirectoryResponse {
  results: DistrictPerson[]
  google_connected: boolean
  known_people: number
}

function useDebounced(value: string, delay = 200) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function PersonLookup({
  label = 'Find a person',
  placeholder = 'Type a name, e.g. Avery Lindqvist',
  onPick,
  canRefresh = false,
}: {
  label?: string
  placeholder?: string
  onPick: (person: DistrictPerson) => void
  /** Records Officers may reload the directory from Google on the spot. */
  canRefresh?: boolean
}) {
  const qc = useQueryClient()
  const refresh = useMutation({
    mutationFn: () =>
      api<{ google: number | null; known: number; error: string }>(
        '/api/staff/district-directory/sync/',
        { method: 'POST', body: {} },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['district-directory'] }),
  })
  const [text, setText] = useState('')
  const [active, setActive] = useState(0)
  const [open, setOpen] = useState(false)
  const query = useDebounced(text.trim())
  const listId = useId()
  const people = useQuery({
    queryKey: ['district-directory', query],
    queryFn: () =>
      api<DirectoryResponse>(`/api/staff/district-directory/?q=${encodeURIComponent(query)}`, {
        fetchAllPages: false,
      }),
    enabled: query.length >= 2,
    staleTime: 60_000,
  })
  const results = query.length >= 2 ? (people.data?.results ?? []) : []

  const pick = (person: DistrictPerson) => {
    onPick(person)
    setText('')
    setOpen(false)
    setActive(0)
  }

  return (
    <div className="relative">
      <label className="nx-field">
        <span className="nx-field__label">{label}</span>
        <input
          className="nx-input"
          role="combobox"
          aria-expanded={open && results.length > 0}
          aria-controls={listId}
          aria-autocomplete="list"
          value={text}
          placeholder={placeholder}
          onChange={(event) => {
            setText(event.target.value)
            setOpen(true)
            setActive(0)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 150)}
          onKeyDown={(event) => {
            if (!results.length) return
            if (event.key === 'ArrowDown') {
              event.preventDefault()
              setActive((value) => Math.min(results.length - 1, value + 1))
            } else if (event.key === 'ArrowUp') {
              event.preventDefault()
              setActive((value) => Math.max(0, value - 1))
            } else if (event.key === 'Enter') {
              event.preventDefault()
              const person = results[active]
              if (person) pick(person)
            }
          }}
        />
        <span className="nx-field__help">
          {people.data && !people.data.google_connected
            ? `Searching ${people.data.known_people} people this system knows. Set the directory reader identity in Settings to search everyone.`
            : 'Searches the district staff directory by name, address, title, or department.'}
          {canRefresh && (
            <>
              {' '}
              <button
                type="button"
                className="font-semibold text-accent underline-offset-2 hover:underline disabled:opacity-60"
                disabled={refresh.isPending}
                onClick={() => refresh.mutate()}
              >
                {refresh.isPending ? 'Refreshing…' : 'Refresh the directory'}
              </button>
              {refresh.data &&
                (refresh.data.error
                  ? ` Google could not be read, so only the ${refresh.data.known} people this system knows were refreshed.`
                  : ` Refreshed ${refresh.data.google ?? 0} Google accounts and ${refresh.data.known} known people.`)}
              {refresh.isError && ' The directory could not be refreshed.'}
            </>
          )}
        </span>
      </label>
      {open && query.length >= 2 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-line bg-surface-raised shadow-lg"
        >
          {people.isPending && <li className="px-3 py-2 text-sm text-ink-muted">Searching…</li>}
          {people.isSuccess && results.length === 0 && (
            <li className="px-3 py-2 text-sm text-ink-muted">No district account matches “{query}”.</li>
          )}
          {results.map((person, index) => (
            <li
              key={person.email}
              role="option"
              aria-selected={index === active}
              className={`cursor-pointer px-3 py-2 text-sm ${index === active ? 'bg-flow-soft' : ''}`}
              onMouseDown={(event) => {
                event.preventDefault()
                pick(person)
              }}
              onMouseEnter={() => setActive(index)}
            >
              <span className="block font-semibold text-ink">{person.name || person.email}</span>
              <span className="block text-xs text-ink-muted">
                {person.email}
                {person.title ? ` · ${person.title}` : ''}
                {person.department ? ` · ${person.department}` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
