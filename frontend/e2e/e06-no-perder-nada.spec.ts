import { expect, newContext, test, answerRecognition, LISTEN_EMAIL, loginUi, newStudent, progress, serverSession, sessionId, startFresh, stubSpeech } from "./support";

const READING = "/study?scope=all_due&skill=recognition";
const LISTENING = "/study?scope=all_due&skill=listening";

test.describe("E06 · No perder nada", () => {
  test("e2e_e06_01_outbox_survives_reload", async ({ page }) => {
    await newStudent(page, "e06-outbox");
    // El servidor no es alcanzable: las respuestas deben quedar en el buzón local (localStorage).
    // (setOffline impediría recargar la propia página, que no tiene service worker; se corta solo la API de respuestas.)
    await page.route("**/api/v1/answers", (route) => route.abort("connectionfailed"));
    await page.goto(READING);
    await expect(progress(page, 0)).toBeVisible();
    const id = await sessionId(page);
    await answerRecognition(page);
    await answerRecognition(page);
    await expect(progress(page, 2)).toBeVisible();

    await page.reload();
    await expect(progress(page, 2)).toBeVisible(); // sigue donde iba, con las 2 en el buzón

    await page.unroute("**/api/v1/answers"); // vuelve la red: se reenvían solas
    await expect.poll(async () => (await serverSession(page, id)).summary.answered, { timeout: 20_000 }).toBe(2);
    await expect.poll(async () => (await serverSession(page, id)).position).toBe(2);
  });

  test("e2e_e06_01_pending_indicator", async ({ page }) => {
    await newStudent(page, "e06-chip");
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/v1/answers", async (route) => {
      await gate;
      await route.continue();
    });
    await page.goto(READING);
    await expect(page.getByText("Guardado", { exact: true })).toBeVisible();
    await answerRecognition(page);
    await expect(page.getByText("Guardando…")).toBeVisible(); // discreto, con respuestas por confirmar
    release();
    await expect(page.getByText("Guardado", { exact: true })).toBeVisible(); // y desaparece al confirmarse
  });

  test("e2e_resume_exact_recognition", async ({ page, browser }) => {
    const email = await newStudent(page, "e06-resume-r");
    await page.goto(READING);
    await expect(progress(page, 0)).toBeVisible();
    const id = await sessionId(page);
    for (let i = 0; i < 3; i++) await answerRecognition(page);
    await expect.poll(async () => (await serverSession(page, id)).summary.answered).toBe(3);

    // Mismo dispositivo: se cierra a la mitad y se vuelve.
    await page.goto("/today");
    await page.goto(`/study?id=${id}`);
    await expect(progress(page, 3)).toBeVisible();
    await expect(page.getByRole("button", { name: /^Mostrar respuesta/ })).toBeVisible();

    // Otro dispositivo: contexto nuevo con la misma cuenta.
    const other = await newContext(browser);
    const p2 = await other.newPage();
    await loginUi(p2, email);
    await p2.goto(`/study?id=${id}`);
    await expect(progress(p2, 3)).toBeVisible();
    await other.close();
  });

  test("e2e_resume_exact_listening", async ({ page }) => {
    await stubSpeech(page);
    await loginUi(page, LISTEN_EMAIL);
    await startFresh(page, LISTENING, page.getByRole("radio").first());
    await expect(page).toHaveURL(/[?&]id=/);
    const id = await sessionId(page);
    for (let i = 0; i < 2; i++) {
      await page.getByRole("radio").first().click();
      await page.getByRole("button", { name: "Continuar" }).click();
    }
    await expect.poll(async () => (await serverSession(page, id)).summary.answered).toBe(2);

    await page.goto("/today");
    await page.goto(`/study?id=${id}`);
    await expect(progress(page, 2)).toBeVisible();
    await expect(page.getByRole("radio").first()).toBeVisible();
  });

  test("e2e_e06_03_rejected_device_relocates", async ({ page, browser }) => {
    const email = await newStudent(page, "e06-reloc");
    await page.goto(READING);
    await expect(progress(page, 0)).toBeVisible();
    const id = await sessionId(page);

    // Dispositivo B abre la misma sesión y se queda en la primera tarjeta.
    const ctxB = await newContext(browser);
    const b = await ctxB.newPage();
    await loginUi(b, email);
    await b.goto(`/study?id=${id}`);
    await expect(progress(b, 0)).toBeVisible({ timeout: 15_000 });

    // Dispositivo A avanza dos tarjetas y las confirma.
    await answerRecognition(page);
    await answerRecognition(page);
    await expect.poll(async () => (await serverSession(page, id)).summary.answered).toBe(2);

    // B responde la tarjeta 1, que ya no corresponde: el servidor la rechaza (stale_card) y B se reubica.
    await answerRecognition(b);
    await expect(progress(b, 2)).toBeVisible({ timeout: 15_000 });
    expect((await serverSession(page, id)).summary.answered).toBe(2); // la de B no tuvo efecto
    await ctxB.close();
  });
});
