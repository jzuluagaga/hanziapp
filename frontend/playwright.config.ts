import os from "node:os";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

/**
 * Pruebas de extremo a extremo (tareas/03). Levanta dos servidores propios:
 *   Django en :8001 con una base temporal *e2e.dev.sqlite3 (migrate + seed_e2e) y
 *   Next en :3001 (build + start) apuntando a ese Django.
 * Nada toca db.sqlite3 ni db.equipo.dev.sqlite3.
 *
 * Variables opcionales: E2E_PYTHON (intérprete de Python con el venv del backend).
 */
const API_PORT = 8001;
const WEB_PORT = 3001;
const API_URL = `http://127.0.0.1:${API_PORT}`;
const WEB_URL = `http://127.0.0.1:${WEB_PORT}`;
const BASE_URL = `http://localhost:${WEB_PORT}`;
const DB_FILE = path.join(os.tmpdir(), "hanzi-e2e.dev.sqlite3"); // debe terminar en e2e.dev.sqlite3
const PYTHON = process.env.E2E_PYTHON ?? (process.platform === "win32" ? "python" : "python3");

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 5_000 },
  // Una sola cuenta y una sola base compartidas: sin paralelismo para no pisarse entre pruebas.
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
    // Q-20: móvil de 360 px de ancho.
    { name: "mobile-360", use: { ...devices["Pixel 5"], viewport: { width: 360, height: 740 } } },
  ],
  webServer: [
    {
      // Base nueva en cada arranque: se borra el archivo, se migra y se siembra.
      command:
        `node -e "require('fs').rmSync(process.env.E2E_DB,{force:true})" && ` +
        `"${PYTHON}" manage.py migrate --noinput && "${PYTHON}" manage.py seed_e2e && ` +
`"${PYTHON}" manage.py runserver 127.0.0.1:${API_PORT} --noreload --nothreading`,
      cwd: "../backend",
      url: `${API_URL}/api/v1/health`,
      timeout: 120_000,
      reuseExistingServer: !process.env.CI,
      env: {
        E2E_DB: DB_FILE,
        DATABASE_URL: `sqlite:///${DB_FILE}`,
        SECRET_KEY: "e2e-solo-pruebas-clave-de-al-menos-32-bytes",
        DEBUG: "True",
        ALLOWED_HOSTS: "127.0.0.1,localhost",
        PYTHONUTF8: "1",
      },
    },
    {
      command: `pnpm build && pnpm start -p ${WEB_PORT}`,
      cwd: ".",
      url: WEB_URL,
      timeout: 300_000,
      reuseExistingServer: !process.env.CI,
      env: { HANZI_API_URL: API_URL },
    },
  ],
});
