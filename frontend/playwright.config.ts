import { defineConfig } from '@playwright/test'

// Sobe a API com banco SQLite temporário e as telas compiladas (npm run build antes).
const porta = 8020
export default defineConfig({
  testDir: './e2e',
  timeout: 120_000,
  use: {
    baseURL: `http://127.0.0.1:${porta}`,
    launchOptions: process.env.DRP_CHROME ? { executablePath: process.env.DRP_CHROME } : {},
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: `rm -rf /tmp/drp_e2e.db /tmp/drp_e2e_backups /tmp/drp_e2e_docs && cd ../backend && DRP_DATABASE_URL=sqlite:////tmp/drp_e2e.db alembic upgrade head && ` +
      `DRP_DATABASE_URL=sqlite:////tmp/drp_e2e.db DRP_PASTA_DOCUMENTOS=/tmp/drp_e2e_docs DRP_PASTA_BACKUPS=/tmp/drp_e2e_backups ` +
      `DRP_ADMIN_EMAIL=admin@exemplo.com.br DRP_ADMIN_SENHA=senha-e2e-12345 DRP_IA_SIMULADA=1 ` +
      `uvicorn app.main:app --port ${porta}`,
    url: `http://127.0.0.1:${porta}/saude`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
