import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

async function accessible(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(
    result.violations.map((issue) => ({
      id: issue.id,
      nodes: issue.nodes.map((node) => node.target),
    })),
  ).toEqual([])
}

test('landing, registration and the safety guide pass automated accessibility checks', async ({
  page,
}) => {
  for (const path of ['/', '/register', '/safety']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await accessible(page)
  }
})
test('dashboard, scan center and light-theme settings pass automated accessibility checks', async ({
  page,
}) => {
  await page.goto('/login')
  await page.getByLabel('Email address').fill('operator@example.org')
  await page.getByLabel('Password', { exact: true }).fill(process.env.SCAMSHIELD_E2E_PASSWORD!)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No risk data yet' })).toBeVisible()
  await accessible(page)
  await page.goto('/scan')
  await expect(page.getByRole('button', { name: 'Run analysis' })).toBeVisible()
  await accessible(page)
  await page.goto('/settings')
  await page.getByRole('radio', { name: 'Dark', exact: true }).check()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('radio', { name: 'Light' }).check()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await accessible(page)
})
