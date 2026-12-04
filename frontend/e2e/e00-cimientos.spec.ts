import { expect, test } from "./support";

/**
 * Brecha conocida (R-CON-15 / 08-contenido.md §1): la página de créditos todavía no
 * nombra la síntesis de voz, porque no hay proveedor elegido y su licencia es "la que
 * fije el proveedor". Mientras sea true, la prueba se ejecuta y se espera que falle
 * (test.fail): sigue vigilando el criterio y avisa en cuanto la página se corrija.
 * Cuando exista el crédito de la voz, ponga esta constante en false.
 */
const VOICE_CREDIT_PENDING = true;

test.describe("E00 · Cimientos", () => {
  // HU-E00-04, criterio 5
  test("e2e_credits_page_lists_licenses", async ({ page }) => {
    test.fail(VOICE_CREDIT_PENDING, "La página de créditos no nombra la síntesis de voz (sin proveedor elegido).");

    await page.goto("/credits");
    const items = page.getByRole("listitem");

    // El sílabo
    await expect(items.filter({ hasText: /sílabo/i })).toContainText(/HSK/);
    // Make Me a Hanzi, con su licencia
    const strokes = items.filter({ hasText: "Make Me a Hanzi" });
    await expect(strokes).toContainText(/Arphic/);
    await expect(strokes).toContainText(/LGPL/);
    // Hanzi Writer, con su licencia
    await expect(items.filter({ hasText: "Hanzi Writer" })).toContainText(/MIT/);
    // La síntesis de voz, con su licencia
    await expect(items.filter({ hasText: /síntesis de voz/i })).toContainText(/licencia/i);
  });
});
