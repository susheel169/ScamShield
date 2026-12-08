import { randomBytes } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { createRequire } from 'node:module'
import process from 'node:process'

const require = createRequire(import.meta.url)
const result = spawnSync(
  process.execPath,
  [require.resolve('@playwright/test/cli'), 'test', ...process.argv.slice(2)],
  {
    stdio: 'inherit',
    env: { ...process.env, SCAMSHIELD_E2E_PASSWORD: randomBytes(32).toString('base64url') },
  },
)
process.exit(result.status ?? 1)
