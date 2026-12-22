import path from 'node:path'

import { expect, test } from '@playwright/test'

import { login, signOut } from './message-workspace.helpers.js'

const caseNumber = 'PRR-E2E-0015'

// The criterion this flow exists for: an officer who asks for approval cannot
// release that package until a colleague approves it, and then releases it
// themselves.
test('officer-release-approval', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  await login(page)
  await page.goto(`/requests/${caseNumber}/release`)
  const steps = page.getByRole('list', { name: 'Release steps' })
  const build = steps.getByRole('button', { name: 'Build package' })
  const ask = steps.getByRole('button', { name: 'Ask for approval first' })
  // Another flow may already have built this case's package.
  await expect(build.or(ask)).toBeVisible()
  if (await build.isVisible()) await build.click()

  await ask.click()
  const dialog = page.getByRole('dialog', { name: 'Ask for approval' })
  await dialog.getByRole('checkbox').check()
  await dialog.getByLabel('Note for the approver').fill('Three agendas, one withheld.')
  await dialog.getByRole('button', { name: 'Ask for approval' }).click()
  await expect(steps.getByText(/Waiting for approval from/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Release and send' })).toHaveCount(0)
  await page.screenshot({ path: path.resolve('../.verification/release-approval-waiting.png') })
  await signOut(page)

  await login(page, 'e2e-observer', 'e2e-observer-local-only')
  await page.goto('/decisions')
  await expect(page.getByText(/Release installment 1, 3 records, to the requester/)).toBeVisible()
  await expect(page.getByText('Three agendas, one withheld.')).toBeVisible()
  await page.screenshot({ path: path.resolve('../.verification/release-approval-decision.png'), fullPage: true })
  const card = page.locator('section, article, div').filter({ hasText: caseNumber }).filter({
    has: page.getByRole('button', { name: 'Send back' }),
  }).last()
  await card.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText(/Release installment 1/)).toHaveCount(0)
  await signOut(page)

  await login(page)
  await page.goto(`/requests/${caseNumber}/release`)
  await expect(steps.getByText(/Approved by Synthetic Observer/)).toBeVisible()
  await steps.getByRole('button', { name: 'Release and send' }).click()
  await expect(page.getByRole('dialog', { name: 'Release installment' }).getByRole('checkbox')).toBeChecked()
  await page.screenshot({ path: path.resolve('../.verification/release-approval-approved.png') })
})
