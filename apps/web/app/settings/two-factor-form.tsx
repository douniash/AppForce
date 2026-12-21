"use client";

import { FormEvent, useEffect, useState } from "react";
import QRCode from "qrcode";
import { apiGet, apiPost } from "@/lib/api";

type TotpStatus = { enabled: boolean; pending: boolean };
type TotpSetup = { secret: string; otpauth_uri: string };
type TotpEnable = { enabled: boolean; recovery_codes: string[] };

function groupedSecret(secret: string): string {
  return secret.replace(/(.{4})/g, "$1 ").trim();
}

export function TwoFactorForm() {
  const [status, setStatus] = useState<TotpStatus | null>(null);
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);

  useEffect(() => {
    void apiGet<TotpStatus>("/auth/2fa")
      .then(setStatus)
      .catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load two-factor status"));
  }, []);

  useEffect(() => {
    if (!setup) {
      setQrDataUrl(null);
      return;
    }
    let cancelled = false;
    void QRCode.toDataURL(setup.otpauth_uri, {
      errorCorrectionLevel: "M",
      margin: 1,
      width: 220,
      color: { dark: "#0b1220", light: "#ffffff" },
    })
      .then((url) => {
        if (!cancelled) setQrDataUrl(url);
      })
      .catch(() => {
        if (!cancelled) setQrDataUrl(null);
      });
    return () => {
      cancelled = true;
    };
  }, [setup]);

  async function startSetup() {
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const next = await apiPost<TotpSetup>("/auth/2fa/setup");
      setSetup(next);
      setStatus({ enabled: false, pending: true });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start two-factor setup");
    } finally {
      setBusy(false);
    }
  }

  async function cancelSetup() {
    setError(null);
    setBusy(true);
    try {
      const next = await apiPost<TotpStatus>("/auth/2fa/cancel");
      setStatus(next);
      setSetup(null);
      setCode("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not cancel setup");
    } finally {
      setBusy(false);
    }
  }

  async function confirmSetup(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const next = await apiPost<TotpEnable>("/auth/2fa/enable", { code });
      setRecoveryCodes(next.recovery_codes);
      setStatus({ enabled: true, pending: false });
      setSetup(null);
      setCode("");
      setMessage("Two-factor authentication is on. Store the recovery codes now.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not enable two-factor authentication");
    } finally {
      setBusy(false);
    }
  }

  async function disable(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const next = await apiPost<TotpStatus>("/auth/2fa/disable", { password, code });
      setStatus(next);
      setPassword("");
      setCode("");
      setRecoveryCodes(null);
      setMessage("Two-factor authentication is off.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not disable two-factor authentication");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card auth-settings">
      <h3>Two-factor authentication</h3>
      <p className="muted">
        After the password, sign-in asks for a code from an authenticator app. Any TOTP app works, including
        Google Authenticator, Microsoft Authenticator, Authy, and 1Password. Recovery codes work once each.
      </p>
      {error ? <p className="error">{error}</p> : null}
      {message ? <p className="ok-text">{message}</p> : null}
      {status ? (
        <p>
          Status: <strong>{status.enabled ? "On" : "Off"}</strong>
        </p>
      ) : null}
      {recoveryCodes ? (
        <div className="recovery-codes">
          <p>Save these recovery codes. Each code works once.</p>
          <ul>
            {recoveryCodes.map((item) => (
              <li key={item}>
                <code>{item}</code>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {!status?.enabled && !setup ? (
        <button type="button" onClick={() => void startSetup()} disabled={busy || !status}>
          Enable two-factor authentication
        </button>
      ) : null}
      {setup ? (
        <form onSubmit={confirmSetup}>
          <p className="muted">
            Open Google Authenticator, Microsoft Authenticator, or another TOTP app on your phone and scan
            this QR code. If you cannot scan, enter the secret manually.
          </p>
          {qrDataUrl ? (
            <img className="totp-qr" src={qrDataUrl} alt="QR code for the authenticator app" width={220} height={220} />
          ) : (
            <p className="muted">Preparing QR code…</p>
          )}
          <p>
            Secret: <code>{groupedSecret(setup.secret)}</code>
          </p>
          <label>
            Authenticator code
            <input
              value={code}
              onChange={(event) => setCode(event.target.value)}
              autoComplete="one-time-code"
              required
            />
          </label>
          <div className="auth-actions">
            <button type="submit" disabled={busy}>
              Confirm and enable
            </button>
            <button type="button" className="secondary" onClick={() => void cancelSetup()} disabled={busy}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}
      {status?.enabled ? (
        <form onSubmit={disable}>
          <label>
            Current password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          <label>
            Authenticator or recovery code
            <input value={code} onChange={(event) => setCode(event.target.value)} required />
          </label>
          <button type="submit" className="secondary" disabled={busy}>
            Disable two-factor authentication
          </button>
        </form>
      ) : null}
    </div>
  );
}
