import { expect, test } from "@playwright/test";
import { E2E_PASSWORD, SEEDED_EMAIL } from "./support";

// Q-11: la credencial de acceso va solo en cookies httpOnly, Secure y SameSite; nunca en el cuerpo ni al alcance de JavaScript.
// Las cookies las pone el servidor de Next (/api/auth/[action]), por eso la prueba es del frontend y no de Django.
// Se pide por `request` (sin navegador), para ver la cabecera Set-Cookie tal como sale del servidor: el arreglo de cookies
// de las demás pruebas (support.ts) solo actúa dentro del navegador. Requiere `next start` (NODE_ENV=production): es lo que corre el CI.
test("test_auth_cookie_flags", async ({ request, page }) => {
  const res = await request.post("/api/auth/login", { data: { email: SEEDED_EMAIL, password: E2E_PASSWORD } });
  expect(res.ok(), `login: ${res.status()}`).toBeTruthy();

  const setCookies = res.headersArray().filter((h) => h.name.toLowerCase() === "set-cookie").map((h) => h.value);
  for (const name of ["hz_access", "hz_refresh"]) {
    const line = setCookies.find((c) => c.startsWith(`${name}=`));
    expect(line, `falta la cookie ${name}: ${setCookies.join(" | ")}`).toBeTruthy();
    expect(line, `${name} sin HttpOnly`).toMatch(/;\s*HttpOnly/i);
    expect(line, `${name} sin Secure`).toMatch(/;\s*Secure/i);
    expect(line, `${name} sin SameSite`).toMatch(/;\s*SameSite=(lax|strict)/i);
  }

  // La credencial no viaja en el cuerpo de la respuesta (un JWT empieza por «eyJ»).
  expect(await res.text()).not.toMatch(/eyJ[\w-]+\.[\w-]+\./);

  // Y JavaScript de la página no puede leerla: con sesión iniciada, document.cookie no la incluye.
  await page.goto("/login");
  await page.evaluate(() => (document.cookie = "visible=1; path=/"));
  const visible = await page.evaluate(() => document.cookie);
  expect(visible).not.toContain("hz_access");
  expect(visible).not.toContain("hz_refresh");
});
