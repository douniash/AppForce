import { apiGet } from "@/lib/api-server";
import { PasswordForm } from "./password-form";
import { TwoFactorForm } from "./two-factor-form";
import { ApiTokensForm } from "./api-tokens-form";

type PlatformStatus = {
  database: string;
  docker_ok: boolean;
  docker_message: string;
  github_ok: boolean;
  github_message: string;
  owner_email: string;
};

export default async function SettingsPage() {
  let status: PlatformStatus | null = null;
  let error: string | null = null;
  try {
    status = await apiGet<PlatformStatus>("/platform/status");
  } catch (e) {
    error = e instanceof Error ? e.message : "API error";
  }

  return (
    <>
      <h2>Settings</h2>
      {error && <p className="error">{error}</p>}
      {status && (
        <div className="card">
          <table>
            <tbody>
              <tr>
                <th>Owner email</th>
                <td>{status.owner_email}</td>
              </tr>
              <tr>
                <th>Database</th>
                <td>{status.database}</td>
              </tr>
              <tr>
                <th>Docker</th>
                <td>
                  <span className={status.docker_ok ? "pill ok" : "pill bad"}>
                    {status.docker_ok ? "reachable" : "unavailable"}
                  </span>
                  <div className="muted">{status.docker_message}</div>
                </td>
              </tr>
              <tr>
                <th>GitHub CLI</th>
                <td>
                  <span className={status.github_ok ? "pill ok" : "pill bad"}>
                    {status.github_ok ? "authenticated" : "not ready"}
                  </span>
                  <div className="muted">{status.github_message}</div>
                </td>
              </tr>
            </tbody>
          </table>
          <p className="muted" style={{ marginTop: "1rem" }}>
            API keys are stored in the Windows credential store (keyring), not in this UI after save. Database
            is local PostgreSQL; see docs/setup/postgresql.md in the repo. Sign-in uses each member password
            and optional two-factor authentication. Team roles are managed on the Team page. Public API tokens
            below call `/v1` and keep the signed-in role. Named secrets are managed on the Vault page.
          </p>
        </div>
      )}
      <PasswordForm />
      <TwoFactorForm />
      <ApiTokensForm />
    </>
  );
}