import { expect, test } from "./support";
import { newStudent, recordEvents, stubSpeech, stubStrokeData } from "./support";

test.describe("E07 · Explorar", () => {
  test("e2e_e07_03_stroke_animation_per_char", async ({ page }) => {
    await stubSpeech(page);
    await stubStrokeData(page);
    const events = recordEvents(page);
    await newStudent(page, "e07-strokes");
    const list = await page.request.get("/api/v1/words?level=1");
    const word = (await list.json())[0] as { id: string; hanzi: string };
    const chars = Array.from(word.hanzi);

    await page.goto(`/dictionary/${word.id}`);
    await expect(page.getByText("Cómo se traza")).toBeVisible();
    for (const c of chars) {
      await expect(page.getByRole("button", { name: `Repetir animación ${c}` })).toBeVisible();
    }
    await expect.poll(() => events.filter((e) => e.name === "stroke_order_played").length).toBeGreaterThanOrEqual(chars.length);
    await expect(page.locator("svg path").first()).toBeAttached();
  });

  // La ficha no distingue un carácter sin datos de trazos: StrokeAnimation solo llama a Hanzi Writer y,
  // si no hay datos, no muestra ningún aviso (no existe clave de i18n para ello). Se probó leyendo el código.
  test.fixme("e2e_e07_03_missing_strokes_notice", () => {
    // Pendiente de producto: abrir incidencia «La ficha no avisa cuando faltan trazos (HU-E07-03 #2)».
  });
});
