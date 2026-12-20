import fs from 'node:fs'
import path from 'node:path'
import assert from 'node:assert/strict'

const distHtml = path.resolve(process.cwd(), 'dist', 'index.html')
assert.ok(fs.existsSync(distHtml), 'frontend/dist/index.html must exist after build')
const html = fs.readFileSync(distHtml, 'utf-8')
assert.ok(html.includes('AU Vaani + VoiceGuard'), 'index.html must contain brand title')
assert.ok(html.includes('/assets/'), 'index.html must reference built Vite asset bundle')

const srcFiles = [
  'src/App.tsx',
  'src/pages/LandingPage.tsx',
  'src/pages/LiveAssistantPage.tsx',
  'src/pages/BankingDashboardPage.tsx',
  'src/pages/SecurityCenterPage.tsx',
  'src/pages/KnowledgeBasePage.tsx',
  'src/pages/EscalationCenterPage.tsx',
  'src/pages/HistoryPage.tsx',
  'src/pages/AnalyticsPage.tsx',
  'src/pages/DemoModePage.tsx',
  'src/pages/EvaluationPage.tsx',
]
for (const f of srcFiles) {
  assert.ok(fs.existsSync(path.resolve(process.cwd(), f)), `Missing frontend page: ${f}`)
}
console.log('Frontend smoke check PASSED: dist bundle and all 10 screens verified.')
