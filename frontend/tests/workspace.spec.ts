import { expect, test, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { execFileSync } from 'node:child_process'
import { resolve } from 'node:path'
import { randomUUID } from 'node:crypto'

declare global {
  interface Window {
    violations: string[]
  }
}

const password = process.env.SCAMSHIELD_E2E_PASSWORD!
function address() {
  return 'browser-' + randomUUID() + '@example.org'
}
async function register(page: Page, name = 'Browser Member') {
  const email = address()
  await page.goto('/register')
  await page.getByLabel('Display name').fill(name)
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Security overview' })).toBeVisible()
  return email
}
async function login(page: Page, email: string, pass = password) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(pass)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}
async function go(page: Page, path: string, title: string) {
  await page.goto(path)
  await expect(page.getByRole('heading', { name: title, exact: true }).first()).toBeVisible()
}

test('public landing, keyboard skip link, capabilities and safety sources', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Pause before you trust.' })).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.getByRole('link', { name: 'Capabilities', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Inside the workspace' })).toBeInViewport()
  await page.getByRole('link', { name: 'Safety center', exact: true }).click()
  await page.getByText('Payments and UPI requests', { exact: true }).click()
  await expect(page.getByText(/Read the payee and amount/)).toBeVisible()
  await expect(page.getByRole('link', { name: 'NPCI fraud awareness' })).toHaveAttribute(
    'href',
    'https://www.npci.org.in/fraud-awareness',
  )
})

test('protected deep link, registration, reload, sign-out and sign-in', async ({ page }) => {
  await page.goto('/history')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByRole('link', { name: 'Create an account' }).click()
  const email = address()
  await page.getByLabel('Display name').fill('Continuity Check')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/history$/)
  await expect(page.getByRole('heading', { name: 'No saved scans' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Scan history', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await login(page, email)
  await expect(page.getByRole('heading', { name: 'Security overview' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'No risk data yet' })).toBeVisible()
  expect(
    await page.evaluate(() => ({
      local: localStorage.length,
      session: sessionStorage.length,
      cookies: document.cookie,
    })),
  ).toEqual({ local: 0, session: 0, cookies: '' })
})

test('invalid login feedback and retry', async ({ page }) => {
  await login(page, address(), 'incorrect-password')
  await expect(page.getByRole('alert')).toContainText('Email or password is incorrect.')
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeEnabled()
})

test('scoped navigation, previews and no fabricated feed', async ({ page }) => {
  await register(page)
  const nav = page.getByRole('navigation', { name: 'Workspace navigation' })
  for (const [label, heading] of [
    ['Scan center', 'Scan center'],
    ['Scan history', 'No saved scans'],
    ['Threat intelligence', 'No indicator feed is connected'],
    ['Community reports', 'Report an incident'],
    ['Safety center', 'Safety center'],
    ['User profile', 'User profile'],
    ['Settings', 'Settings'],
  ]) {
    await nav.getByRole('link', { name: label, exact: true }).click()
    await expect(page.getByRole('heading', { name: heading, exact: true }).first()).toBeVisible()
  }
  await expect(nav.getByRole('link', { name: 'Admin workspace' })).toHaveCount(0)
  await page.goto('/admin')
  await expect(page).toHaveURL(/\/unauthorized$/)
  await expect(page.getByRole('heading', { name: 'Administrator access required' })).toBeVisible()
  expect((await page.request.get('/api/v1/admin/users')).status()).toBe(403)
  await go(page, '/does-not-exist', 'Page not found')
})

test('all seven modules validate locally, discard drafts and require explicit submission', async ({
  page,
}) => {
  await register(page)
  await go(page, '/scan', 'Scan center')
  const requests: string[] = []
  page.on('request', (req) => requests.push(req.method() + ' ' + req.url()))
  const nav = page.getByRole('navigation', { name: 'Scan modules' })
  await expect(nav.getByRole('link')).toHaveCount(7)
  await page.getByLabel('Website address').fill('not a website')
  await expect(page.getByText('Enter a full website address or URI.')).toBeVisible()
  await page.getByLabel('Website address').fill('https://example.org/sample-draft')
  await expect(page.getByText(/Input format accepted/)).toBeVisible()
  for (const label of [
    'Message analyzer',
    'Email phishing analyzer',
    'Job offer analyzer',
    'UPI fraud analyzer',
  ]) {
    await nav.getByRole('link', { name: label }).click()
    await expect(page.getByRole('heading', { name: label, exact: true })).toBeVisible()
    const input = page.getByRole('textbox')
    await input.fill('abc')
    await expect(page.getByText('Use 4–12,000 characters of redacted text.')).toBeVisible()
    await input.fill('A sufficiently long redacted excerpt.')
    await expect(page.getByText(/Safety has not been assessed/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Run analysis' })).toBeEnabled()
  }
  for (const name of ['Screenshot analyzer', 'QR code scanner']) {
    await nav.getByRole('link', { name }).click()
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
    const input = page.locator('input[type=file]')
    await input.setInputFiles({
      name: 'sample.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('local'),
    })
    await expect(page.getByText('Choose a PNG or JPEG image.')).toBeVisible()
    await input.setInputFiles({
      name: 'image.png',
      mimeType: 'image/png',
      buffer: Buffer.from([137, 80, 78, 71]),
    })
    await expect(page.getByText(/Safety has not been assessed/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Run analysis' })).toBeEnabled()
  }
  await nav.getByRole('link', { name: 'URL scanner' }).click()
  await expect(page.getByLabel('Website address')).toHaveValue('')
  expect(
    requests.filter(
      (r) => !r.startsWith('GET ') || r.includes('/api/') || r.includes('example.org'),
    ),
  ).toEqual([])
  await go(page, '/history', 'No saved scans')
})

test('profile edit, persistent light, dark and system preferences', async ({ page }) => {
  await register(page)
  await go(page, '/profile', 'User profile')
  await page.getByLabel('Display name').fill('Updated Member')
  await page.getByRole('button', { name: 'Save profile' }).click()
  await expect(page.getByRole('status')).toContainText('Profile saved.')
  await go(page, '/settings', 'Settings')
  await page.getByRole('radio', { name: 'Light' }).check()
  await page.getByLabel('Scan history retention').selectOption('7')
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByText('Preferences saved.')).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.reload()
  await expect(page.getByRole('radio', { name: 'Light' })).toBeChecked()
  await expect(page.getByLabel('Scan history retention')).toHaveValue('7')
  await page.getByRole('radio', { name: 'System' }).check()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByRole('status')).toContainText('Preferences saved.')
  await page.emulateMedia({ colorScheme: 'light' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.emulateMedia({ colorScheme: 'dark' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('radio', { name: 'Dark', exact: true }).check()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByRole('status')).toContainText('Preferences saved.')
  await go(page, '/dashboard', 'Security overview')
  await expect(page.getByText('Welcome back, Updated Member.')).toBeVisible()
})

test('password change requires sign-in with the new password', async ({ page }) => {
  const email = await register(page)
  await go(page, '/settings', 'Settings')
  const changed = randomUUID() + '-changed'
  await page.getByLabel('Current password', { exact: true }).fill(password)
  await page.getByLabel('New password', { exact: true }).fill(changed)
  await page.getByRole('button', { name: 'Change password', exact: true }).click()
  await expect(page.getByText('Password changed. Sign in with your new password.')).toBeVisible()
  await login(page, email, changed)
  await expect(page.getByRole('heading', { name: 'Security overview' })).toBeVisible()
})

test('risk chart and history reflect persisted test records and deletion', async ({ page }) => {
  await page.addInitScript(() => {
    window.violations = []
    document.addEventListener('securitypolicyviolation', (e) =>
      window.violations.push(e.effectiveDirective),
    )
  })
  await login(page, 'fixture@example.org')
  await expect(page.locator('.risk-chart')).toBeVisible()
  await expect(page.locator('.risk-chart li').filter({ hasText: 'medium' })).toContainText('1')
  await expect(page.locator('.risk-chart svg').first()).toBeVisible()
  expect(await page.evaluate(() => window.violations)).toEqual([])
  await go(page, '/history', 'Scan history')
  await page.getByRole('button', { name: 'Delete URL scanner record' }).click()
  await page.getByRole('button', { name: 'Delete record', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No saved scans' })).toBeVisible()
  expect(await page.evaluate(() => window.violations)).toEqual([])
  await go(page, '/dashboard', 'No risk data yet')
})

test('admin status changes revoke active sessions and write audit entries', async ({
  page,
  browser,
  baseURL,
}) => {
  const ctx = await browser.newContext({ baseURL })
  const member = await ctx.newPage()
  try {
    const email = await register(member, 'Status Check')
    await login(page, 'operator@example.org')
    await page.getByRole('link', { name: 'Admin workspace' }).click()
    await expect(page.getByText('Database ready')).toBeVisible()
    const row = page.getByRole('row').filter({ hasText: email })
    await row.getByRole('button', { name: 'Disable' }).click()
    await page.getByRole('button', { name: 'Confirm disable' }).click()
    await expect(row).toContainText('Disabled')
    await member.reload()
    await expect(member).toHaveURL(/\/login$/)
    await row.getByRole('button', { name: 'Enable' }).click()
    await page.getByRole('button', { name: 'Confirm enable' }).click()
    await expect(row).toContainText('Active')
    await page.getByRole('button', { name: 'Audit events' }).click()
    await expect(
      page.getByRole('cell', { name: 'account.enabled', exact: true }).first(),
    ).toBeVisible()
  } finally {
    await ctx.close()
  }
})

for (const [name, width, height] of [
  ['phone', 390, 844],
  ['tablet', 768, 1024],
  ['desktop', 1440, 900],
] as const) {
  test(name + ' layout, navigation and bounded width', async ({ page }) => {
    await page.setViewportSize({ width, height })
    await register(page)
    await expect(page.getByRole('heading', { name: 'No risk data yet' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(
      await page
        .locator('.stat')
        .evaluateAll((cards) => cards.every((card) => card.scrollWidth <= card.clientWidth + 1)),
    ).toBe(true)
    if (width < 850) {
      const trigger = page.getByRole('button', { name: 'Open navigation' })
      await trigger.click()
      await expect(page.getByRole('dialog', { name: 'Navigation menu' })).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(trigger).toBeFocused()
      await trigger.click()
      await page.getByRole('dialog').getByRole('link', { name: 'Scan center' }).click()
    } else {
      await page
        .getByRole('navigation', { name: 'Workspace navigation' })
        .getByRole('link', { name: 'Scan center' })
        .click()
    }
    await expect(page.getByRole('heading', { name: 'Scan center', exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await expect(page.getByRole('button', { name: 'Run analysis' })).toBeDisabled()
  })
}

test('a failed dashboard request can be retried without showing an invented count', async ({
  page,
}) => {
  let reject = true
  await page.route('**/api/v1/dashboard', (route) =>
    reject
      ? route.fulfill({ status: 503, json: { detail: 'Temporary service interruption.' } })
      : route.continue(),
  )
  await register(page)
  await expect(page.getByRole('alert')).toContainText('Temporary service interruption.')
  await expect(page.getByText('Completed scans', { exact: true })).toHaveCount(0)
  reject = false
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'No risk data yet' })).toBeVisible()
})

test('real scan, saved evidence, dashboard, filtering and erasure', async ({ page }) => {
  await register(page)
  await go(page, '/scan/message', 'Scan center')
  await page
    .getByLabel('Message excerpt')
    .fill('Send your OTP immediately. Private example marker.')
  await page.getByRole('button', { name: 'Run analysis' }).click()
  await expect(page.getByRole('heading', { name: 'High-risk indicators detected.' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Request to disclose a secret' })).toBeVisible()
  expect(
    (
      await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
    ).violations.map((x) => x.id),
  ).toEqual([])
  await page.getByRole('link', { name: 'Open saved report' }).click()
  await expect(page.getByRole('heading', { name: 'Scan report', exact: true })).toBeVisible()
  const savedId = new URL(page.url()).pathname.split('/').pop()!
  await expect(page.getByText('Private example marker.')).toHaveCount(0)
  await go(page, '/dashboard', 'Security overview')
  await expect(page.locator('.record-list').getByText('high risk', { exact: true })).toBeVisible()
  await go(page, '/history', 'Scan history')
  await page.getByLabel('Filter by module').selectOption('job')
  await expect(page.getByRole('heading', { name: 'No saved scans' })).toBeVisible()
  await page.getByLabel('Filter by module').selectOption('message')
  await page.getByRole('combobox', {name:'Risk',exact:true}).selectOption('low')
  await expect(page.getByRole('heading', { name: 'No saved scans' })).toBeVisible()
  await page.getByRole('combobox', {name:'Risk',exact:true}).selectOption('high')
  await page.getByLabel('Scan ID', { exact: true }).fill(savedId)
  await page.getByRole('button', { name: 'Search history' }).click()
  await page.getByRole('button', { name: 'Delete Message analyzer record' }).click()
  await page.getByRole('button', { name: 'Delete record', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No saved scans' })).toBeVisible()
})

test('native image scans, email upload and private results on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await register(page)
  await go(page, '/settings', 'Settings')
  await page.getByLabel('Scan history retention').selectOption('0')
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByRole('status')).toContainText('Preferences saved.')
  for (const [module, heading] of [
    ['qr', 'No significant warning signs detected by the completed checks.'],
    ['screenshot', 'High-risk indicators detected.'],
  ]) {
    await go(page, '/scan/' + module, 'Scan center')
    const image = execFileSync('python', ['-m', 'tests.browser_image', module], {
      cwd: resolve('../backend'),
    })
    await page.locator('input[type=file]').setInputFiles({
      name: 'synthetic.png',
      mimeType: 'image/png',
      buffer: Buffer.from(image.toString(), 'base64'),
    })
    await page.getByRole('button', { name: 'Run analysis' }).click()
    await expect(page.getByRole('heading', { name: heading })).toBeVisible()
    await page.getByText('View processed image').click()
    await expect(
      page.getByRole('img', { name: 'Metadata-free preview of the submitted image' }),
    ).toBeVisible()
    await expect(page.getByText('No report was retained.', { exact: false })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await go(page, '/scan/email', 'Scan center')
  await page.getByLabel('Upload an .eml file').check()
  await page.getByLabel('Email message file').setInputFiles({
    name: 'synthetic.eml',
    mimeType: 'message/rfc822',
    buffer: Buffer.from(
      'From: Team <test@example.com>\r\nSubject: Office meeting\r\n\r\nThe team meeting is tomorrow morning.',
    ),
  })
  await page.getByRole('button', { name: 'Run analysis' }).click()
  await expect(page.getByRole('heading', { name: 'Analysis result' })).toBeVisible()
  await go(page, '/history', 'No saved scans')
})

test('URL, payment and recruitment reports explain different evidence', async ({ page }) => {
  await register(page)
  for (const [module, label, entry, title] of [
    ['url', 'Website address', 'https://127.0.0.1/sample', 'Numeric destination'],
    [
      'upi',
      'Payment request excerpt',
      'To receive your refund, enter your UPI PIN.',
      'Credential requested to receive money',
    ],
    [
      'job',
      'Offer excerpt',
      'Pay a mandatory registration fee for a guaranteed job.',
      'Upfront recruitment payment',
    ],
  ]) {
    await go(page, '/scan/' + module, 'Scan center')
    await page.getByLabel(label).fill(entry)
    await page.getByRole('button', { name: 'Run analysis' }).click()
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  }
})

test('redesigned dashboard has seven real scanner links and collapsible navigation', async ({
  page,
}) => {
  await register(page)
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  const launch = page.getByRole('region', { name: 'What would you like to check?' })
  await expect(launch.getByRole('link')).toHaveCount(7)
  for (const module of ['url', 'message', 'email', 'job', 'upi', 'screenshot', 'qr']) {
    await expect(launch.locator(`a[href="/scan/${module}"]`)).toBeVisible()
  }
  await page.getByRole('button', { name: 'Collapse sidebar' }).click()
  await expect(page.locator('.workspace')).toHaveClass(/sidebar-collapsed/)
  await page.getByRole('button', { name: 'Expand sidebar' }).click()
  await expect(page.locator('.workspace')).not.toHaveClass(/sidebar-collapsed/)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  )
  await launch.getByRole('link', { name: 'Messages' }).click()
  await expect(page.getByRole('heading', { name: 'Message analyzer' })).toBeVisible()
})

test('member submits, independent moderator publishes, member withdraws', async ({
  page,
  browser,
  baseURL,
}) => {
  const ctx = await browser.newContext({ baseURL })
  const moderator = await ctx.newPage()
  try {
    await register(page)
    await go(page, '/scan/message', 'Scan center')
    await page.getByLabel('Message excerpt').fill('Please share your one-time passcode.')
    await page.getByRole('button', { name: 'Run analysis' }).click()
    await page.getByRole('link', { name: 'Report this pattern' }).click()
    await page.getByRole('checkbox', { name: /Share this saved scan/ }).check()
    await page.getByLabel('Observed pattern').selectOption('upfront_fee')
    await page.getByRole('button', { name: 'Submit report', exact: true }).click()
    await expect(page.getByText('Report submitted for review.')).toBeVisible()
    await expect(page.getByRole('cell', { name: 'submitted', exact: true })).toBeVisible()
    await login(moderator, 'operator@example.org')
    await expect(moderator.getByRole('heading', { name: 'Security overview' })).toBeVisible()
    await go(moderator, '/admin', 'Administrator workspace')
    await moderator.getByRole('button', { name: 'Report moderation' }).click()
    await moderator.getByLabel('Pattern filter').selectOption('upfront_fee')
    await moderator.getByRole('button', { name: 'Review', exact: true }).click()
    await expect(moderator.getByText(/text\.secret/)).toBeVisible()
    await moderator.getByRole('button', { name: 'Start review' }).click()
    await moderator.getByRole('button', { name: 'Publish pattern count' }).click()
    await expect(moderator.getByRole('button', { name: 'Reopen review' })).toBeVisible()
    await page.getByRole('button', { name: 'Reviewed patterns' }).click()
    await expect(page.getByRole('cell', { name: 'Upfront fee or deposit' })).toBeVisible()
    await page.getByRole('button', { name: 'Your reports' }).click()
    await page.getByRole('button', { name: 'Withdraw', exact: true }).click()
    await page.getByRole('button', { name: 'Confirm withdrawal' }).click()
    await expect(page.getByText('Report withdrawn.')).toBeVisible()
    await page.getByRole('button', { name: 'Reviewed patterns' }).click()
    await expect(page.getByRole('heading', { name: 'No published reports' })).toBeVisible()
    expect(
      (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()).violations,
    ).toEqual([])
  } finally {
    await ctx.close()
  }
})
test('laptop sidebar fits, short navigation remains reachable, mobile report filters fit', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1366, height: 768 })
  await login(page, 'operator@example.org')
  await expect(page.getByRole('heading', { name: 'Security overview' })).toBeVisible()
  const nav = page.locator('.sidebar .side-nav')
  expect(await nav.evaluate((el) => el.scrollHeight <= el.clientHeight + 1)).toBe(true)
  await expect(page.locator('.work-footer')).toHaveText('Developed by Susheel Kumar')
  await page.setViewportSize({ width: 1100, height: 460 })
  await nav.getByRole('link', { name: 'Admin workspace' }).click()
  await expect(page.getByRole('heading', { name: 'Administrator workspace' })).toBeVisible()
  await page.setViewportSize({ width: 360, height: 740 })
  await go(page, '/community', 'Community reports')
  await page.getByRole('button', { name: 'Your reports' }).click()
  await expect(page.getByLabel('Pattern filter')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
