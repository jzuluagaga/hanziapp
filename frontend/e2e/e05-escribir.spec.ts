import { expect, test, canvas, drawStroke, newStudent, recordEvents, serverSession, sessionId, stubSpeech, stubStrokeData } from "./support";

const START = "/study?scope=all_due&skill=writing";
const guidedBadge = (p: import("@playwright/test").Page) => p.getByText("Con guía", { exact: true });
const recallBadge = (p: import("@playwright/test").Page) => p.getByText("De memoria", { exact: true });

test.describe("E05 · Escribir", () => {
  test.beforeEach(async ({ page }) => {
    await stubSpeech(page);
    await stubStrokeData(page); // sin red externa: los trazos los sirve la propia prueba
  });

  test("e2e_e05_01_new_char_guided_then_recall", async ({ page }) => {
    await newStudent(page, "e05-guided");
    await page.goto(START);
    // Carácter nuevo: primero con guía y sin botones de calificación.
    await expect(guidedBadge(page)).toBeVisible();
    await expect(page.getByRole("button", { name: /^(No )?[Rr]ecordé/ })).toHaveCount(0);
    await expect(canvas(page)).toBeVisible();
    await expect(canvas(page).locator("svg")).toBeVisible();

    await drawStroke(page, canvas(page), 0);
    await drawStroke(page, canvas(page), 1);
    await page.getByRole("button", { name: "Ahora de memoria" }).click();

    // Enseguida, de memoria.
    await expect(recallBadge(page)).toBeVisible();
    await expect(guidedBadge(page)).toHaveCount(0);
  });

  test("e2e_e05_03_auto_hint_after_misses", async ({ page }) => {
    const events = recordEvents(page);
    await newStudent(page, "e05-hint");
    await page.goto(START);
    await expect(guidedBadge(page)).toBeVisible();
    await expect(canvas(page).locator("svg")).toBeVisible();
    await drawStroke(page, canvas(page), 0);
    await drawStroke(page, canvas(page), 1);
    await page.getByRole("button", { name: "Ahora de memoria" }).click();
    await expect(recallBadge(page)).toBeVisible();

    // auto_hint_after_misses = 3 (config.autoHintAfterMisses): tres errores seguidos en el mismo trazo.
    for (let i = 0; i < 3; i++) await drawStroke(page, canvas(page), "wrong");
    await expect(page.getByText(/La pista cuenta/)).toBeVisible();
    await expect.poll(() => events.some((e) => e.name === "writing_hint_shown" && e.props.auto === true)).toBe(true);
  });

  test("e2e_resume_exact_writing", async ({ page }) => {
    await newStudent(page, "e05-resume");
    await page.goto(START);
    await expect(guidedBadge(page)).toBeVisible();
    await expect(page).toHaveURL(/[?&]id=/);
    const id = await sessionId(page);

    await drawStroke(page, canvas(page), 0); // intento parcial: queda un trazo por hacer
    await page.reload();

    // Vuelve al mismo carácter, limpio: otra vez con guía, sin nada respondido.
    await expect(guidedBadge(page)).toBeVisible();
    await expect(canvas(page).locator("svg")).toBeVisible();
    const s = await serverSession(page, id);
    expect(s.summary.answered).toBe(0);
    expect(s.position).toBe(0);
  });

  // Estos dos criterios no tienen pantalla en la aplicación (se probó leyendo el código, no se cambió):
  //  - HU-E05-01 #3: al iniciar escritura no hay selector «con guía / de memoria»; el modo lo decide la tarjeta
  //    (nuevo → guía, luego memoria). Tampoco existe una «sesión con guía» aparte.
  test.fixme("e2e_e05_01_choose_guided_or_recall", () => {
    // Pendiente de producto: abrir incidencia «Falta el selector guía/memoria al iniciar escritura (HU-E05-01 #3)».
  });
});
