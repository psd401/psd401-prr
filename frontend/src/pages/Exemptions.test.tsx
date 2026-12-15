// ABOUTME: Regression tests for the exemption taxonomy screen.
// ABOUTME: Read-only reviewers must still see each citation's description.
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fakeResponse, page, renderPage } from '../test/pageHarness'
import { Exemptions } from './Exemptions'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('Exemptions', () => {
  it('shows exemption descriptions to read-only reviewers', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => fakeResponse(page([
      {
        id: 1,
        citation: '20 U.S.C. § 1232g',
        short_name: 'FERPA',
        description: 'Protects student education records.',
        active: true,
      },
    ]))))

    renderPage(<Exemptions roles={['reviewer']} />)

    expect(await screen.findByText('Protects student education records.')).toBeInTheDocument()
    expect(screen.queryByText(/second review/i)).not.toBeInTheDocument()
  })

  it('offers no second-review switch when adding an exemption', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => fakeResponse(page([]))))
    renderPage(<Exemptions roles={['records_officer']} />)

    await screen.findByText('No exemptions configured.')
    await userEvent.setup().click(screen.getByRole('button', { name: 'Add exemption' }))
    expect(await screen.findByLabelText(/Description/)).toBeInTheDocument()
    expect(screen.queryByText(/second review/i)).not.toBeInTheDocument()
  })

  it('explains when no exemptions are configured', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => fakeResponse(page([]))))
    renderPage(<Exemptions roles={['reviewer']} />)

    expect(await screen.findByText('No exemptions configured.')).toBeInTheDocument()
  })
})
