"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import Script from "next/script";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/primitives";
import { useT, type Key } from "@/lib/i18n";
import { loadConfig, loginWithGoogle } from "@/lib/store/actions";
import { useDb } from "@/lib/store/db";

const CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? "";
const KNOWN = ["account_suspended", "signup_closed", "policy_not_accepted", "adult_required", "rate_limited", "network"] as const;

type GoogleId = {
  initialize: (o: { client_id: string; callback: (r: { credential?: string }) => void }) => void;
  renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
};
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

/**
 * HU-E02-03: acceso y registro con Google (R-CTA-07). Si no hay cliente configurado, no se muestra.
 * Cuenta nueva: se piden las mismas casillas que en el registro por correo antes de crearla.
 */
export function GoogleButton({ cohort }: { cohort?: string }) {
  if (!CLIENT_ID) return null;
  return <GoogleAccess cohort={cohort} />;
}

function GoogleAccess({ cohort }: { cohort?: string }) {
  const { t, lang } = useT();
  const router = useRouter();
  const db = useDb();
  const box = useRef<HTMLDivElement>(null);
  const [pending, setPending] = useState<{ idToken: string; email: string } | null>(null);
  const [policy, setPolicy] = useState(false);
  const [adult, setAdult] = useState(false);
  const [reminder, setReminder] = useState(false); // opcional: nunca marcado por defecto
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!db.config) void loadConfig();
  }, [db.config]);

  async function submit(idToken: string, withConsent: boolean) {
    setBusy(true);
    setError(null);
    let consent;
    if (withConsent) {
      const policyVersion = db.config?.policy_version ?? (await loadConfig())?.policy_version ?? "";
      consent = { policyVersion, isAdult: adult, reminderConsent: reminder, cohort };
    }
    const r = await loginWithGoogle(idToken, consent);
    setBusy(false);
    if (r.ok) {
      router.replace("/today");
    } else if (r.key === "google_consent_required") {
      setPending({ idToken, email: r.email ?? "" });
    } else {
      const known = (KNOWN as readonly string[]).includes(r.key);
      if (!known) setPending(null); // token rechazado o vencido: hay que volver a pulsar el botón
      setError(t(known ? (`error.${r.key}` as Key) : r.key === "not_authenticated" ? "auth.google.failed" : "error.generic"));
    }
  }

  // El callback de Google se registra una sola vez; siempre llama a la versión actual de `submit`.
  const handler = useRef<(credential: string) => void>(() => {});
  handler.current = (credential) => void submit(credential, false);

  function setup() {
    const gid = window.google?.accounts.id;
    if (!gid || !box.current) return;
    gid.initialize({ client_id: CLIENT_ID, callback: (r) => r.credential && handler.current(r.credential) });
    gid.renderButton(box.current, {
      type: "standard",
      theme: "outline",
      size: "large",
      shape: "pill",
      text: "continue_with",
      logo_alignment: "left",
      locale: lang,
      width: Math.min(400, box.current.clientWidth || 320),
    });
  }

  const missingConsent = !policy || !adult;

  return (
    <div className="mt-6 space-y-4">
      <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive" onReady={setup} />
      <div className={pending ? "hidden" : "space-y-4"}>
        <div className="flex items-center gap-3 text-sm font-semibold text-ink-3" aria-hidden>
          <span className="h-px flex-1 bg-border" />
          {t("auth.or")}
          <span className="h-px flex-1 bg-border" />
        </div>
        <div ref={box} className="flex min-h-11 justify-center" />
      </div>

      {pending && (
        <form
          noValidate
          className="space-y-4 rounded-[22px] bg-surface p-4"
          onSubmit={(e) => {
            e.preventDefault();
            setSubmitted(true);
            if (!missingConsent) void submit(pending.idToken, true);
          }}
        >
          <h2 className="text-lg font-extrabold">{t("auth.google.consent.title")}</h2>
          <p className="text-sm text-ink-2">{t("auth.google.consent.body", { email: pending.email })}</p>
          <div className="space-y-3">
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
          {error && (
            <p role="alert" className="rounded-2xl bg-error-soft px-4 py-3 text-sm font-semibold text-error">
              {error}
            </p>
          )}
          <Button type="submit" block size="lg" disabled={busy}>
            {t("auth.google.consent.cta")}
          </Button>
          <p className="text-center">
            <button type="button" className="text-sm font-bold text-info hover:underline" onClick={() => { setPending(null); setError(null); setSubmitted(false); }}>
              {t("auth.google.consent.cancel")}
            </button>
          </p>
        </form>
      )}

      {!pending && error && (
        <p role="alert" className="rounded-2xl bg-error-soft px-4 py-3 text-sm font-semibold text-error">
          {error}
        </p>
      )}
    </div>
  );
}
