"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import Script from "next/script";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/primitives";
import { useT, type Key } from "@/lib/i18n";
import { loadConfig, loginWithGoogle } from "@/lib/store/actions";
import { useDb } from "@/lib/store/db";

const CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? "";
const KNOWN = ["account_suspended", "signup_closed", "policy_not_accepted", "adult_required", "rate_limited", "network"] as const;

type TokenResponse = { access_token?: string; error?: string };
type TokenClient = { requestAccessToken: () => void };
type OAuth2 = {
  initTokenClient: (o: {
    client_id: string;
    scope: string;
    callback: (r: TokenResponse) => void;
    error_callback?: (e: { type: string }) => void;
  }) => TokenClient;
};
declare global {
  interface Window {
    google?: { accounts?: { oauth2?: OAuth2 } };
  }
}

/**
 * HU-E02-03: acceso y registro con Google (R-CTA-07), en dos piezas que usan las páginas de acceso y registro:
 * - `GoogleButton`: botón propio con el estilo de la app. Abre la ventana de Google (cliente de tokens de
 *   Google Identity Services) y envía el `access_token` al backend, que lo verifica.
 * - `GoogleConsent`: si la cuenta no existe, un paso aparte que reemplaza la pantalla y pide las mismas
 *   casillas que el registro por correo antes de crearla (R-CTA-05, R-DAT-02).
 * Sin `NEXT_PUBLIC_GOOGLE_CLIENT_ID` no se muestra nada. El token solo vive en memoria mientras la persona decide.
 */
export function useGoogleAuth() {
  const { t } = useT();
  const router = useRouter();
  const db = useDb();
  const [pending, setPending] = useState<{ token: string; email: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(token: string, consent?: { isAdult: boolean; reminderConsent: boolean; cohort?: string }) {
    setBusy(true);
    setError(null);
    const policyVersion = consent ? (db.config?.policy_version ?? (await loadConfig())?.policy_version ?? "") : "";
    const r = await loginWithGoogle(token, consent && { ...consent, policyVersion });
    setBusy(false);
    if (r.ok) {
      router.replace("/today");
    } else if (r.key === "google_consent_required") {
      setPending({ token, email: r.email ?? "" });
    } else {
      const known = (KNOWN as readonly string[]).includes(r.key);
      if (!known) setPending(null); // token rechazado o vencido: hay que volver a pulsar el botón
      setError(t(known ? (`error.${r.key}` as Key) : r.key === "not_authenticated" ? "auth.google.failed" : "error.generic"));
    }
  }

  return {
    enabled: Boolean(CLIENT_ID),
    pending,
    busy,
    error,
    submit,
    begin: () => {
      setBusy(true);
      setError(null);
    },
    abort: () => setBusy(false),
    cancel: () => {
      setPending(null);
      setError(null);
    },
  };
}

export type GoogleAuth = ReturnType<typeof useGoogleAuth>;

/** "Continuar con Google" y el separador hacia el formulario de correo. */
export function GoogleButton({ google }: { google: GoogleAuth }) {
  const { t } = useT();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (window.google?.accounts?.oauth2) setReady(true); // el script ya estaba cargado (volver desde el paso de consentimiento)
  }, []);
  if (!google.enabled) return null;

  function open() {
    const oauth2 = window.google?.accounts?.oauth2;
    if (!oauth2) return;
    google.begin();
    oauth2
      .initTokenClient({
        client_id: CLIENT_ID,
        scope: "openid email profile",
        callback: (r) => (r.access_token ? void google.submit(r.access_token) : google.abort()),
        error_callback: () => google.abort(), // ventana cerrada o bloqueada
      })
      .requestAccessToken();
  }

  return (
    <div className="mb-6 space-y-4">
      <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive" onReady={() => setReady(true)} />
      <Button variant="outline" size="lg" block onClick={open} disabled={!ready || google.busy} className="bg-card">
        <GoogleLogo />
        {t("auth.google.cta")}
      </Button>
      {google.error && (
        <p role="alert" className="rounded-2xl bg-error-soft px-4 py-3 text-sm font-semibold text-error">
          {google.error}
        </p>
      )}
      <div className="flex items-center gap-3 text-sm font-semibold text-ink-3" aria-hidden>
        <span className="h-px flex-1 bg-border" />
        {t("auth.orEmail")}
        <span className="h-px flex-1 bg-border" />
      </div>
    </div>
  );
}

/** Paso aparte para una cuenta nueva: la página lo muestra en lugar de sus formularios. */
export function GoogleConsent({ google, cohort }: { google: GoogleAuth; cohort?: string }) {
  const { t } = useT();
  const [policy, setPolicy] = useState(false);
  const [adult, setAdult] = useState(false);
  const [reminder, setReminder] = useState(false); // opcional: nunca marcado por defecto
  const [submitted, setSubmitted] = useState(false);
  if (!google.pending) return null;
  const { token, email } = google.pending;
  const missingConsent = !policy || !adult;

  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        setSubmitted(true);
        if (!missingConsent) void google.submit(token, { isAdult: adult, reminderConsent: reminder, cohort });
      }}
    >
      <div className="flex items-center gap-3 rounded-[22px] border-2 border-border bg-card px-4 py-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-surface">
          <GoogleLogo />
        </span>
        <div className="min-w-0">
          <p className="text-xs font-semibold text-ink-3">{t("auth.google.consent.as")}</p>
          <p className="truncate font-bold">{email}</p>
        </div>
      </div>

      <div className="space-y-3 rounded-[22px] bg-surface p-4">
        <Checkbox id="google-policy" checked={policy} onChange={setPolicy}>
          {t("auth.signup.policy.pre")}{" "}
          <Link href="/data-policy" target="_blank" className="font-bold text-info underline">
            {t("auth.signup.policy.link")}
          </Link>
        </Checkbox>
        <Checkbox id="google-adult" checked={adult} onChange={setAdult}>
          {t("auth.signup.age")}
        </Checkbox>
        <div className="h-px bg-border" />
        <Checkbox id="google-reminder" checked={reminder} onChange={setReminder}>
          {t("auth.signup.reminder")} <span className="text-ink-3">({t("common.optional").toLowerCase()})</span>
        </Checkbox>
      </div>
      {submitted && missingConsent && (
        <p role="alert" className="rounded-2xl bg-error-soft px-4 py-3 text-sm font-semibold text-error">
          {t("auth.signup.required")}
        </p>
      )}
      {google.error && (
        <p role="alert" className="rounded-2xl bg-error-soft px-4 py-3 text-sm font-semibold text-error">
          {google.error}
        </p>
      )}
      <Button type="submit" block size="lg" disabled={google.busy}>
        {t("auth.google.consent.cta")}
      </Button>
      <p className="text-center">
        <button type="button" className="text-sm font-bold text-info hover:underline" onClick={google.cancel}>
          {t("auth.google.consent.cancel")}
        </button>
      </p>
    </form>
  );
}

/** La «G» de Google con sus colores (pautas de marca de Google para botones propios). */
function GoogleLogo() {
  return (
    <svg viewBox="0 0 48 48" className="size-5 shrink-0" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}
