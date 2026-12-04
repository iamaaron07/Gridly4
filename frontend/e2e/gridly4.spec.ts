import { expect, test, type Page } from '@playwright/test'

const PASSWORD = 'Demo@1234'
const SHOTS = process.env.E2E_SCREENSHOT_DIR

async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible()
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('every navigation item leads to a real page', async ({ page }) => {
  await login(page, 'manager.lakeside@demo.example.com')
  const items: [string, RegExp][] = [
    ['Overview', /Lakeside Business Park/], ['Communities', /^Communities$/], ['Energy Marketplace', /Energy Marketplace/],
    ['AI Forecasting', /AI Forecasting/], ['Financial Analytics', /Financial Analytics/], ['Battery Management', /Battery Management/],
    ['Carbon Intelligence', /Carbon Intelligence/], ['Blockchain Ledger', /Blockchain Ledger/], ['AI Assistant', /AI Energy Assistant/],
    ['Integrations', /Integrations/], ['Settings', /Settings/],
  ]
  for (const [label, heading] of items) {
    await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: label }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
    await expect(page.getByRole('alert').filter({ hasText: /error|failed/i })).toHaveCount(0)
    await shot(page, `nav-${label.toLowerCase().replace(/\s+/g, '-')}`)
  }
})

test('overview shows simulated-data labels and real figures', async ({ page }) => {
  await login(page, 'manager.lakeside@demo.example.com')
  await expect(page.getByText('Simulated data').first()).toBeVisible()
  await expect(page.getByText('Current consumption')).toBeVisible()
  await expect(page.getByText('Trading opportunities')).toBeVisible()
})

test('finance filters change the displayed values and KPIs are traceable', async ({ page }) => {
  await login(page, 'manager.lakeside@demo.example.com')
  await page.goto('/finance')
  const kpi = page.locator('text=Estimated savings vs baseline').locator('xpath=ancestor::div[contains(@class,"rounded-2xl")][1]')
  await expect(kpi).toBeVisible()
  const before = await kpi.textContent()
  await page.getByRole('button', { name: '7D' }).click()
  await expect.poll(async () => kpi.textContent()).not.toBe(before)
  await kpi.getByRole('button', { name: /how is this calculated/i }).click()
  await expect(kpi.getByText('baseline cost − net energy cost')).toBeVisible()
  await shot(page, 'finance-7d')
})

test('full trade workflow: requirement → match → proposal → acceptance → simulated verification & settlement', async ({ browser }) => {
  const buyer = await browser.newPage()
  await login(buyer, 'manager.lakeside@demo.example.com')
  await buyer.goto('/marketplace')
  await buyer.getByRole('button', { name: /publish requirement/i }).click()
  await buyer.getByLabel('Energy required (kWh)').fill('120')
  await buyer.getByLabel('Maximum price /kWh').fill('7.5')
  await buyer.getByRole('button', { name: /publish & find matches/i }).click()
  await expect(buyer.getByText(/matching engine found/i)).toBeVisible()
  await shot(buyer, 'requirement-matches')
  await buyer.getByRole('button', { name: /done/i }).click()

  await buyer.getByRole('tab', { name: /ai matches/i }).click()
  await expect(buyer.getByRole('dialog')).toHaveCount(0)
  const card = buyer.getByTestId('match-card').filter({ hasText: 'Greenfield Institute Campus' }).filter({ hasText: 'You buy' }).first()
  await card.getByRole('button', { name: /why this match/i }).click()
  await expect(card.getByText(/weight 25%/i).first()).toBeVisible()
  await shot(buyer, 'match-explanation')
  await card.getByRole('button', { name: /create trade proposal/i }).click()
  await buyer.getByRole('dialog').getByRole('button', { name: /send proposal/i }).click()
  await expect(buyer.getByText(/proposal sent/i)).toBeVisible()

  const seller = await browser.newPage()
  await login(seller, 'manager.greenfield@demo.example.com')
  await seller.goto('/marketplace?tab=proposals')
  const row = seller.locator('li', { hasText: 'Lakeside Business Park' }).filter({ has: seller.getByRole('button', { name: 'Accept' }) }).first()
  await row.getByRole('button', { name: 'Accept' }).click()
  await expect(seller.getByText(/accepted — trade TRD-/i)).toBeVisible()
  // newest proposal is listed first; after acceptance it offers a link to its trade
  await seller.locator('li', { hasText: 'Lakeside Business Park' }).first().getByRole('button', { name: /view trade/i }).click()
  await expect(seller.getByRole('heading', { name: /Trade TRD-/ })).toBeVisible()

  await seller.getByRole('button', { name: /request delivery verification/i }).click()
  await seller.getByRole('button', { name: /run verification/i }).click()
  await seller.getByRole('dialog').getByRole('button', { name: /^verify$/i }).click()
  await expect(seller.getByText('Simulated', { exact: true }).first()).toBeVisible()
  await seller.getByRole('button', { name: /initiate settlement/i }).click()
  await seller.getByRole('button', { name: /confirm simulated settlement/i }).click()
  await expect(seller.getByText(/trade is now settled/i)).toBeVisible()
  await expect(seller.getByText(/not a record of physical electricity delivery/i)).toBeVisible()
  await expect(seller.getByText('not on-chain (simulated)').or(seller.getByText('no on-chain transaction')).first()).toBeVisible()
  await shot(seller, 'trade-settled')
})

test('viewer cannot trade; integrations never claim false connections', async ({ page }) => {
  await login(page, 'viewer@demo.example.com')
  await page.goto('/marketplace')
  await expect(page.getByRole('button', { name: /publish surplus/i })).toBeDisabled()
  await page.goto('/integrations')
  await expect(page.getByText('Not configured').first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Stripe payments' })).toBeVisible()
  await shot(page, 'integrations')
})

test('assistant answers from application data', async ({ page }) => {
  await login(page, 'manager.lakeside@demo.example.com')
  await page.goto('/assistant')
  await page.getByRole('button', { name: 'Which communities have energy surplus?' }).click()
  await expect(page.getByText(/Communities with open surplus offers/)).toBeVisible()
  await expect(page.getByText(/intent: Surplus Communities/)).toBeVisible()
  await shot(page, 'assistant')
})

test('register, create community and see it on the dashboard', async ({ page }) => {
  const email = `e2e.${Date.now()}@example.com`
  await page.goto('/register')
  await page.getByLabel('Full name').fill('E2E Tester')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('Passw0rd!x')
  await page.getByRole('button', { name: /create account/i }).click()
  await expect(page.getByRole('dialog', { name: /create a community/i })).toBeVisible()
  await page.getByLabel('Community name').fill('E2E Solar Society')
  await page.getByLabel('City', { exact: true }).fill('Pune')
  await page.getByRole('dialog').getByRole('button', { name: /^create community$/i }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'E2E Solar Society' })).toBeVisible({ timeout: 30_000 })
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Overview' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'E2E Solar Society' })).toBeVisible()
  await expect(page.getByText('Community Admin').first()).toBeVisible()
})
