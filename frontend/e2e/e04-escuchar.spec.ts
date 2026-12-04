import { expect, test } from "./support";
import { newStudent, recordEvents, removeSpeech, spoken, stubSpeech } from "./support";

const START = "/study?scope=all_due&skill=recognition";

test.describe("E04 · Escuchar", () => {
  test("e2e_e04_01_audio_plays_on_request", async ({ page }) => {
    await stubSpeech(page);
    const events = recordEvents(page);
    await newStudent(page, "e04-play");
    await page.goto(START);
    await expect(page.getByRole("button", { name: /^Mostrar respuesta/ })).toBeVisible();

    await page.waitForTimeout(800); // da tiempo a que algo suene solo, si fuera el caso
    expect(await spoken(page)).toBe(0);

    await page.getByRole("button", { name: /^Mostrar respuesta/ }).click();
    await page.waitForTimeout(500);
    expect(await spoken(page)).toBe(0); // revelar tampoco lo reproduce

    await page.getByRole("button", { name: "Reproducir audio" }).first().click();
    await expect.poll(() => spoken(page)).toBe(1);
    await expect.poll(() => events.some((e) => e.name === "audio_played")).toBe(true);
  });

  test("e2e_e04_01_audio_failure_does_not_block", async ({ page }) => {
    await removeSpeech(page); // el audio de marcador `tts:` no tiene con qué sonar
    const events = recordEvents(page);
    await newStudent(page, "e04-fail");
    await page.goto(START);
    await page.getByRole("button", { name: /^Mostrar respuesta/ }).click();
    await page.getByRole("button", { name: "Reproducir audio" }).first().click();

    await expect(page.getByText("Tu navegador no puede reproducir el audio.")).toBeVisible();
    await expect.poll(() => events.some((e) => e.name === "audio_failed")).toBe(true);

    // La tarjeta sigue funcionando: se puede calificar y pasa a la siguiente.
    await page.getByRole("button", { name: /^Recordé/ }).click();
    await expect(page.getByText(/^1 de \d+$/)).toBeVisible();
    await expect(page.getByRole("button", { name: /^Mostrar respuesta/ })).toBeVisible();
  });
});
