import path from 'node:path'

import { expect, test } from '@playwright/test'

import { fixtureRequestNumber, login } from './message-workspace.helpers.js'

// The criterion this flow exists for: an officer pastes terms into the Vault
// search, leaves to copy more from elsewhere in the case, and finds the first
// paste still there. Before this, leaving the Scope stage emptied the box.
test('officer-vault-search-draft', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  await login(page)
  await page.goto(`/requests/${fixtureRequestNumber}/scope`)

  // This case already has a collection, so the scope form starts folded.
  await page.getByText('Scope: request intent and Vault count').click()
  const query = page.getByLabel('Vault search query')
  await query.fill('"field project" OR "general contractor"')
  await page.getByLabel('Specific district accounts').check()
  await page.getByLabel('Custodian accounts').fill('clerk@psd401.net')

  await page.getByRole('link', { name: 'Messages', exact: true }).click()
  await expect(page).toHaveURL(/\/messages$/)
  await expect(query).toHaveCount(0)
  await page.goBack()
  await expect(query).toHaveValue('"field project" OR "general contractor"')
  await expect(page.getByLabel('Custodian accounts')).toHaveValue('clerk@psd401.net')

  // A reload is the other way back.
  await query.fill('"field project" OR "general contractor" OR "bid tab"')
  await page.reload()
  await expect(query).toHaveValue('"field project" OR "general contractor" OR "bid tab"')
  await expect(page.getByText(/not been counted yet/)).toBeVisible()
  await page.getByText(/not been counted yet/).scrollIntoViewIfNeeded()
  await page.screenshot({
    path: path.resolve('../.verification/officer-vault-search-draft.png'),
    fullPage: false,
  })

  await page.getByRole('button', { name: 'Discard my changes' }).click()
  await expect(page.getByText(/not been counted yet/)).toBeHidden()
  await expect(query).not.toHaveValue(/bid tab/)
})
