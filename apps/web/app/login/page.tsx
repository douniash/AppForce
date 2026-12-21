"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiGet, apiPost } from "@/lib/api";
import { helpFor } from "@/lib/page-help";

type AuthStatus = {
  setup_required: boolean;
  authenticated: boolean;
  owner_email: string;
  email: string | null;
  display_name: string | null;
  two_factor_required: boolean;
  two_factor_enabled: boolean;
};

export default function LoginPage() {
  const router = useRouter();
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  useEffect(() => {
    void apiGet<AuthStatus>("/auth/status")
      .then((next) => {
        setStatus(next);
        setEmail(next.owner_email);
        setNeedsCode(next.two_factor_required);
        if (next.authenticated) router.replace("/");
      })
      .catch((cause) => setError(cause instanceof Error ? cause.message : "API error"));
  }, [router]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!status) return;
    setError(null);
    if (status.setup_required && password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    setBusy(true);
    try {
      if (needsCode) {
        await apiPost<AuthStatus>("/auth/2fa/verify", { code });
        router.replace("/");
        router.refresh();
        return;
      }
      if (status.setup_required) {
        await apiPost<AuthStatus>("/auth/setup", { password });
        router.replace("/");
        router.refresh();
        return;
      }
      const next = await apiPost<AuthStatus>("/auth/login", { email, password });
      if (next.two_factor_required) {
        setNeedsCode(true);
        setPassword("");
        return;
      }
      router.replace("/");
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  }

  const setup = Boolean(status?.setup_required);
  const help = helpFor("/login");

  return (
    <div className="auth-screen">
      <div className="auth-help-wrap">
        <div className="auth-help-bar">
          <button type="button" className="topbar-help" aria-label="Help" aria-expanded={helpOpen} onClick={() => setHelpOpen((open) => !open)}>
            ?
          </button>
        </div>
        {helpOpen ? (
          <section className="page-help card" id="page-help">
            <p className="studio-eyebrow">Help</p>
            <h3>{help.title}</h3>
            <p>
              <strong>What this page is for.</strong> {help.purpose}
            </p>
            <p>
              <strong>What you can do here</strong>
            </p>
            <ul>
              {help.actions.map((action) => (
                <li key={action}>{action}</li>
              ))}
            </ul>
          </section>
        ) : null}
      <form className="auth-card" onSubmit={onSubmit}>
        <p className="auth-kicker">AppForge AI</p>
        <h1>{needsCode ? "Two-factor code" : setup ? "Set owner password" : "Sign in"}</h1>
        <p className="muted">
          {needsCode
            ? "Enter the 6-digit code from your authenticator app, or a recovery code."
            : setup
              ? "This is the first sign-in on this machine. Choose a password of at least 10 characters."
              : "Sign in with your team email and password."}
        </p>
        {error ? <p className="error">{error}</p> : null}
        {needsCode ? (
          <label>
            Authenticator or recovery code
            <input
              value={code}
              onChange={(event) => setCode(event.target.value)}
              autoComplete="one-time-code"
              inputMode="numeric"
              required
            />
          </label>
        ) : (
          <>
            {!setup ? (
              <label>
                Email
                <input
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  autoComplete="username"
                  required
                />
              </label>
            ) : null}
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete={setup ? "new-password" : "current-password"}
                minLength={setup ? 10 : 1}
                required
              />
            </label>
            {setup ? (
              <label>
                Confirm password
                <input
                  type="password"
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                  autoComplete="new-password"
                  minLength={10}
                  required
                />
              </label>
            ) : null}
          </>
        )}
        <button type="submit" disabled={busy || !status}>
          {busy ? "Please wait…" : needsCode ? "Verify code" : setup ? "Save password and continue" : "Sign in"}
        </button>
      </form>
      </div>
    </div>
  );
}
