import { expect, test } from "./support";
import { loginUi, SEEDED_EMAIL } from "./support";

test.describe("E02 · Crear cuenta", () => {
  test("e2e_signup_page_is_noindex", async ({ page }) => {
    await page.goto("/signup");
    await expect(page.locator("#email")).toBeVisible();
    // Un buscador lee la etiqueta robots del documento: debe pedir no ser indexada.
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
  });

  test("e2e_logout_clears_access", async ({ page, context }) => {
    await loginUi(page, SEEDED_EMAIL);
    const names = async () => (await context.cookies()).map((c) => c.name);
    expect(await names()).toEqual(expect.arrayContaining(["hz_access", "hz_refresh"]));

    await page.goto("/me/settings");
    await page.getByRole("button", { name: "Cerrar acceso" }).click();
    await expect(page).toHaveURL(/\/login/);

    const left = await names();
    expect(left).not.toContain("hz_access");
    expect(left).not.toContain("hz_refresh");

    // Una ruta privada ya no abre: lleva a acceder.
    await page.goto("/today");
    await expect(page).toHaveURL(/\/login/);
  });
});
