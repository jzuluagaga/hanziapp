import { expect, newStudent, progress, recordEvents, stubSpeech, test } from "./support";

// Q-19: se puede estudiar solo con teclado. Sin un solo clic del mouse: revelar (Espacio), oír el audio (Tab + Enter),
// calificar (2 = Recordé, 1 = No recordé), y el foco siempre se ve.
// Notas de alcance, para la auditoría:
//  - «Deshacer» (HU-E03-05, R-REP-11) es de la V2 y no existe todavía: no se prueba aquí.
//  - La tarjeta de lectura no tiene una tecla propia para el audio: se llega al botón con Tab y se activa con Enter.
test("e2e_study_session_keyboard_only", async ({ page }) => {
  await stubSpeech(page);
  const events = recordEvents(page);
  await newStudent(page, "q19-keys");
  await page.goto("/study?scope=all_due&skill=recognition");
  await expect(progress(page, 0)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Mostrar respuesta/ })).toBeVisible();

  // 1) Revelar con Espacio.
  await expect(async () => {
    await page.keyboard.press("Space");
    await expect(page.getByRole("button", { name: /^Recordé/ })).toBeVisible({ timeout: 500 });
  }).toPass();
  await expect(page.getByText(/^es-/).first()).toBeVisible();

  // 2) Oír el audio: Tab hasta el botón, con el foco visible en cada parada.
  let reached = false;
  for (let i = 0; i < 20 && !reached; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el === document.body) return null;
      const cs = getComputedStyle(el);
      const outline = cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0;
      const ring = cs.boxShadow !== "none";
      return { label: el.getAttribute("aria-label") ?? el.textContent?.trim().slice(0, 30), visible: outline || ring };
    });
    expect(info, "el foco se perdió al navegar con Tab").not.toBeNull();
    expect(info!.visible, `foco no visible en: ${info!.label}`).toBe(true);
    reached = info!.label === "Reproducir audio";
  }
  expect(reached, "no se llegó al botón de audio con Tab").toBe(true);
  await page.keyboard.press("Enter");
  await expect.poll(() => events.some((e) => e.name === "audio_played")).toBe(true);

  // 3) Calificar con el teclado: 2 = Recordé; la siguiente tarjeta aparece.
  await page.keyboard.press("2");
  await expect(progress(page, 1)).toBeVisible();

  // 4) Y 1 = No recordé en la siguiente.
  await expect(async () => {
    await page.keyboard.press("Space");
    await expect(page.getByRole("button", { name: /^No recordé/ })).toBeVisible({ timeout: 500 });
  }).toPass();
  await page.keyboard.press("1");
  await expect(progress(page, 2)).toBeVisible();
});
