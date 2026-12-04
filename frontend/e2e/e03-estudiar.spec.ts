import { expect, test, answerRecognition, finishRecognition, newStudent, progress } from "./support";

const START = "/study?scope=all_due&skill=recognition";

test.describe("E03 · Estudiar hoy", () => {
  test("e2e_e03_02_reveal_then_grade", async ({ page }) => {
    await newStudent(page, "e03-reveal");
    await page.goto(START);
    const show = page.getByRole("button", { name: /^Mostrar respuesta/ });
    await expect(show).toBeVisible();

    // Antes de revelar: ni significado (el sembrado los publica como «es-<hanzi>») ni calificación.
    await expect(page.getByText(/^es-/)).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Recordé/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^No recordé/ })).toHaveCount(0);

    await show.click();
    await expect(page.getByText(/^es-/).first()).toBeVisible();
    await expect(page.getByRole("button", { name: /^Recordé/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /^No recordé/ })).toBeVisible();
  });

  test("e2e_e03_03_new_card_has_two_grades", async ({ page }) => {
    await newStudent(page, "e03-two");
    await page.goto(START);
    await expect(page.getByText("Nueva", { exact: true })).toBeVisible(); // cuenta nueva: todo es nuevo
    await page.getByRole("button", { name: /^Mostrar respuesta/ }).click();

    // Solo dos calificaciones: nada de «Fácil», «Difícil», «Bien», «Otra vez».
    const grades = page.getByRole("button", { name: /^(No )?[Rr]ecordé/ });
    await expect(grades).toHaveCount(2);
    await expect(page.getByRole("button", { name: /Fácil|Difícil|Bien|Otra vez/ })).toHaveCount(0);
  });

  test("e2e_e03_04_summary_offers_next_skill", async ({ page }) => {
    await newStudent(page, "e03-next");
    await page.goto("/today");
    await page.getByRole("link", { name: "Estudiar hoy" }).click();
    await expect(page).toHaveURL(/\/study/);
    await finishRecognition(page);
    // Terminada la lectura, el resumen ofrece la siguiente habilidad con algo pendiente.
    await expect(page.getByRole("heading", { name: "¡Sesión completa!" })).toBeVisible();
    await expect(page.getByRole("button", { name: /^Seguir con / })).toBeVisible();
  });

  test("e2e_study_today_chains_skills", async ({ page }) => {
    await newStudent(page, "e03-chain");
    await page.goto("/today");
    await page.getByRole("link", { name: "Estudiar hoy" }).click();
    await finishRecognition(page);
    const next = page.getByRole("button", { name: /^Seguir con / });
    const skip = page.getByRole("button", { name: /^Saltar / });
    await expect(next).toBeVisible();
    await expect(skip).toBeVisible(); // se puede saltar la siguiente habilidad
    await skip.click();
    // Tras saltar: o se ofrece la siguiente con algo pendiente, o se cierra la cadena.
    await expect(page).toHaveURL(/skill=writing/);
  });

  test("e2e_next_card_does_not_wait_for_network", async ({ page }) => {
    await newStudent(page, "e03-slow");
    // Red lenta: el servidor tarda 3 s en recibir cada respuesta.
    await page.route("**/api/v1/answers", async (route) => {
      await new Promise((r) => setTimeout(r, 3000));
      await route.continue().catch(() => {});
    });
    await page.goto(START);
    await expect(progress(page, 0)).toBeVisible();
    await page.getByRole("button", { name: /^Mostrar respuesta/ }).click();
    const ms = await page.evaluate(
      () =>
        new Promise<number>((resolve) => {
          const t0 = performance.now();
          const seen = () => /(^|\n)\s*1 de \d+\s*($|\n)/.test(document.body.innerText);
          const obs = new MutationObserver(() => {
            if (seen()) { obs.disconnect(); resolve(performance.now() - t0); }
          });
          obs.observe(document.body, { subtree: true, childList: true, characterData: true });
          const pass = Array.from(document.querySelectorAll("button")).find((b) => /^Recordé/.test(b.textContent ?? ""));
          pass!.click();
        }),
    );
    expect(ms).toBeLessThan(100);
    await answerRecognition(page); // y la siguiente también fluye sin esperar
  });
});
