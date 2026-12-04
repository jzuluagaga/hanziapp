import { expect, test as base, type Browser, type BrowserContext, type Locator, type Page } from "@playwright/test";

export { expect };

/** Datos que crea `manage.py seed_e2e` (backend/content/management/commands/seed_e2e.py). */
export const E2E_PASSWORD = "claveSegura-HanziApp-4821";
export const LISTEN_EMAIL = "e2e-listen@example.com"; // 30 palabras con «Recordé» en lectura desde ayer
export const SEEDED_EMAIL = "e2e@example.com";
const POLICY_VERSION = "2026-11"; // config.dataPolicyVersion (R-DAT-01)

/** Cuenta nueva por prueba: estado limpio, sin depender de lo que hicieron otras pruebas. */
export async function newStudent(page: Page, tag: string) {
  const email = `${tag}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
  const res = await page.request.post("/api/auth/register", {
    data: {
      name: "E2E", email, password: E2E_PASSWORD, cohort: "", reminder_consent: false,
      is_adult: true, policy_version: POLICY_VERSION, timezone: "America/Bogota",
    },
  });
  expect(res.ok(), `registro de ${email}: ${res.status()}`).toBeTruthy();
  // Las cookies de la respuesta se pasan al navegador sin Secure (WebKit las rechaza sobre http).
  const origin = new URL(res.url()).origin;
  const cookies = res.headersArray().filter((h) => h.name.toLowerCase() === "set-cookie").map((h) => {
    const [pair] = h.value.split(";");
    const i = pair.indexOf("=");
    return { name: pair.slice(0, i).trim(), value: pair.slice(i + 1), url: origin, httpOnly: true, sameSite: "Lax" as const };
  });
  await page.context().addCookies(cookies);
  return email;
}

/** Acceso por la pantalla real (HU-E02-02). */
export async function loginUi(page: Page, email: string) {
  await page.goto("/login");
  // WebKit es más lento en hidratar: si se pulsa antes, el formulario se envía "a la antigua" y recarga /login.
  await page.waitForLoadState("networkidle");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(E2E_PASSWORD);
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.url().includes("/api/auth/login")),
    page.getByRole("button", { name: "Acceder" }).click(),
  ]);
  const cookies = (await page.context().cookies()).map((c) => c.name);
  expect(res.status(), `login: ${res.status()} ${(await res.text()).slice(0, 200)}; cookies: ${cookies}`).toBe(200);
  await expect(page, `tras el login, cookies del contexto: ${cookies}`).toHaveURL(/\/today/);
}

/** El navegador del CI no siempre trae síntesis de voz: se sustituye por una que solo cuenta. */
export async function stubSpeech(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__spoken = 0;
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: { cancel() {}, speak() { (w.__spoken as number)++; }, getVoices: () => [] },
    });
    w.SpeechSynthesisUtterance = function (this: Record<string, unknown>, text: string) { this.text = text; };
  });
}
export const spoken = (page: Page) => page.evaluate(() => (window as unknown as { __spoken: number }).__spoken);

/** Quita la síntesis de voz: el audio de marcador `tts:` falla como en un navegador sin ella. */
export async function removeSpeech(page: Page) {
  await page.addInitScript(() => {
    try { delete (window as unknown as Record<string, unknown>).speechSynthesis; } catch {}
    try { delete (Window.prototype as unknown as Record<string, unknown>).speechSynthesis; } catch {}
  });
}

/** Registra los nombres de los eventos que el navegador envía a /api/v1/events. */
export function recordEvents(page: Page) {
  const events: { name: string; props: Record<string, unknown> }[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/v1/events")) {
      const body = r.postDataJSON() as { name: string; props?: Record<string, unknown> };
      events.push({ name: body.name, props: body.props ?? {} });
    }
  });
  return events;
}

/** Hanzi Writer carga los trazos de jsDelivr: sin red externa se sirven datos propios de dos trazos. */
export async function stubStrokeData(page: Page, missing: string[] = []) {
  await page.route(/hanzi-writer-data/, async (route) => {
    const char = decodeURIComponent(route.request().url().split("/").pop()!.replace(".json", ""));
    if (missing.includes(char)) return route.fulfill({ status: 404, body: "" });
    await route.fulfill({
      contentType: "application/json",
      headers: { "access-control-allow-origin": "*" },
      body: JSON.stringify({
        strokes: [
          "M 150 340 L 870 340 L 870 436 L 150 436 Z",
          "M 460 700 L 560 700 L 560 100 L 460 100 Z",
        ],
        medians: [[[150, 388], [510, 388], [870, 388]], [[510, 700], [510, 400], [510, 100]]],
        radStrokes: [],
      }),
    });
  });
}

/** Coordenadas de datos de Hanzi Writer (1024 × 1024, y hacia arriba, centro en y = 388) → pantalla. */
async function screenPoint(host: Locator, x: number, y: number) {
  const box = (await host.boundingBox())!;
  const pad = 14; // padding de writing-card.tsx
  const scale = (box.width - 2 * pad) / 1024;
  return { x: box.x + pad + x * scale, y: box.y + box.height / 2 - (y - 388) * scale };
}

export const STROKES = [
  [[150, 388], [870, 388]],
  [[510, 700], [510, 100]],
];
const WRONG = [[200, 150], [330, 650]];

export async function drawStroke(page: Page, host: Locator, index: number | "wrong") {
  await host.locator("svg").first().waitFor({ state: "visible" }); // Hanzi Writer ya dibujó el carácter
  await page.waitForTimeout(300); // y dejó listo el modo de escritura (en WebKit tarda un poco más)
  const pts = index === "wrong" ? WRONG : STROKES[index];
  const [a, b] = pts;
  const steps = 16;
  const first = await screenPoint(host, a[0], a[1]);
  await page.mouse.move(first.x, first.y);
  await page.mouse.down();
  for (let i = 1; i <= steps; i++) {
    const p = await screenPoint(host, a[0] + ((b[0] - a[0]) * i) / steps, a[1] + ((b[1] - a[1]) * i) / steps);
    await page.mouse.move(p.x, p.y);
  }
  await page.mouse.up();
}

export const canvas = (page: Page) => page.locator("div.touch-none");

/** Lectura: revela y califica con los botones (HU-E03-01). */
export async function answerRecognition(page: Page, grade: "pass" | "fail" = "pass") {
  await page.getByRole("button", { name: /^Mostrar respuesta/ }).click();
  await page.getByRole("button", { name: grade === "pass" ? /^Recordé/ : /^No recordé/ }).click();
}

export const progress = (page: Page, done: number) => page.getByText(new RegExp(`^${done} de \\d+$`));

/** Responde «Recordé» hasta que aparezca el resumen o el fin de la cadena. */
export async function finishRecognition(page: Page) {
  const end = page.getByRole("heading", { name: /Sesión completa|Terminaste lo de hoy/ });
  const show = page.getByRole("button", { name: /^Mostrar respuesta/ });
  for (let i = 0; i < 80; i++) {
    await expect(end.or(show)).toBeVisible();
    if (await end.isVisible()) return;
    await answerRecognition(page);
  }
  throw new Error("la sesión de lectura no terminó");
}

/** Abre una sesión; si ya había una a medias, la descarta (la cuenta de escucha se reutiliza). */
export async function startFresh(page: Page, url: string, ready: Locator) {
  await page.goto(url);
  const conflict = page.getByRole("button", { name: "Descartar y empezar otra" });
  await expect(ready.or(conflict)).toBeVisible();
  if (await conflict.isVisible()) {
    await conflict.click();
    await expect(ready).toBeVisible();
  }
}

/** El id aparece en la URL cuando la sesión ya se creó (`router.replace`): se espera, no se lee de golpe. */
export async function sessionId(page: Page) {
  await expect(page).toHaveURL(/[?&]id=/);
  return new URL(page.url()).searchParams.get("id")!;
}

/** Estado de la sesión en el servidor, pedido desde el propio navegador (con las cookies reales de la página). */
export async function serverSession(page: Page, id: string) {
  const out = await page.evaluate(async (sid) => {
    const res = await fetch(`/api/v1/sessions/${sid}`, { credentials: "include" });
    return { status: res.status, body: res.ok ? await res.json() : await res.text() };
  }, id);
  expect(out.status, `GET /sessions/${id}: ${JSON.stringify(out.body).slice(0, 200)}`).toBe(200);
  return out.body.session as { position: number; summary: { answered: number } };
}

/**
 * `next start` marca las cookies de sesión como Secure y WebKit las descarta sobre http. Solo en las pruebas
 * se escriben a mano en el contexto, sin Secure (la aplicación no se toca; en producción va por HTTPS).
 */
export async function allowInsecureCookies(context: BrowserContext) {
  await context.route("**/api/auth/**", async (route) => {
    const res = await route.fetch();
    const headers = res.headers();
    const raw = (headers["set-cookie"] ?? "").split("\n").filter(Boolean);
    const origin = new URL(route.request().url()).origin;
    for (const line of raw) {
      const parts = line.split(";").map((p) => p.trim());
      const i = parts[0].indexOf("=");
      const name = parts[0].slice(0, i);
      const value = parts[0].slice(i + 1);
      const maxAge = parts.find((p) => /^max-age=/i.test(p));
      const seconds = maxAge ? Number(maxAge.split("=")[1]) : undefined;
      if (seconds === 0 || value === "") {
        await context.clearCookies({ name });
      } else {
        await context.addCookies([{
          name, value, url: origin, httpOnly: true, sameSite: "Lax",
          ...(seconds ? { expires: Math.floor(Date.now() / 1000) + seconds } : {}),
        }]);
      }
    }
    if (raw.length) headers["set-cookie"] = raw.map((c) => c.replace(/;\s*secure/gi, "")).join("\n");
    await route.fulfill({ response: res, headers });
  });
}

/** Misma `test` de Playwright, con las cookies sin Secure en cada contexto. */
export const test = base.extend({
  context: async ({ context }, use) => {
    await allowInsecureCookies(context);
    await use(context);
  },
});

/** Contexto adicional (otro dispositivo) con las mismas ayudas. */
export async function newContext(browser: Browser) {
  const ctx = await browser.newContext();
  await allowInsecureCookies(ctx);
  return ctx;
}
