import path from 'node:path'

import { expect, test } from '@playwright/test'

import { login } from './message-workspace.helpers.js'

// The criterion this flow exists for: a reviewer opens a group, sees every
// proposal in it on its own page, and decides the ones they select together.
test('reviewer-redaction-group-review', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  await login(page, 'e2e-reviewer', 'e2e-reviewer-local-only')
  await page.goto('/requests/PRR-E2E-0012/redact')

  await page.getByRole('button', { name: /Email address.*3 proposals on 3 records/ }).click()
  const proposals = page.getByRole('list', { name: 'Proposals in this group' }).getByRole('listitem')
  await expect(proposals).toHaveCount(3)
  await expect.poll(() => proposals.first().getByRole('img').evaluate(
    (image) => (image as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)

  await proposals.nth(0).getByRole('checkbox').check()
  await proposals.nth(1).getByRole('checkbox').check()
  await page.screenshot({
    path: path.resolve('../.verification/reviewer-redaction-group-review.png'),
    fullPage: false,
  })
  await page.getByRole('button', { name: 'Accept selected' }).click()
  await expect(page.getByText(/^Accepted 2\./)).toBeVisible()
  await expect(proposals).toHaveCount(1)

  await page.getByLabel('Select all 1').check()
  await page.getByRole('button', { name: 'Dismiss selected' }).click()
  await page.getByLabel('Why dismiss them').fill('This is a shared team address.')
  await page.getByRole('button', { name: 'Dismiss 1' }).click()
  await expect(page.getByText('No proposals are left in this group.')).toBeVisible()

  await page.getByRole('button', { name: 'Back to all proposals' }).click()
  await expect(page.getByRole('button', { name: /Email address/ })).toHaveCount(0)
})
