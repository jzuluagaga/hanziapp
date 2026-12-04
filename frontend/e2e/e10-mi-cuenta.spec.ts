import { expect, test } from "./support";

// R-DAT-11 / HU-E10-02 #5: la política debe nombrar a todos los proveedores que tratan datos y su país.
// Hoy la página (`/data-policy`) solo trae 4 secciones genéricas (responsable, datos, usos, derechos):
// no nombra ningún proveedor. Según Docs/ participan al menos la síntesis de voz de Google y el envío de
// correo (Resend). No se cambia la aplicación: la prueba queda como `test.fail` hasta que se corrija
// (abrir incidencia «La política de datos no lista proveedores ni países, R-DAT-11»). Al corregirlo,
// Playwright avisará de que «se esperaba que fallara» y bastará quitar la línea `test.fail`.
const PROVIDERS_PENDING = true;

test.describe("E10 · Mi cuenta y mis datos", () => {
  test("e2e_e10_02_policy_lists_providers", async ({ page }) => {
    test.fail(PROVIDERS_PENDING, "La política no nombra proveedores ni países (R-DAT-11)");
    await page.goto("/data-policy");
    await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible(); // la página carga
    const text = page.locator("main, body").first();
    await expect(text).toContainText(/proveedores?/i);
    await expect(text).toContainText(/Google/);
    await expect(text).toContainText(/Resend/);
    await expect(text).toContainText(/país|Estados Unidos|Colombia/i);
  });
});
