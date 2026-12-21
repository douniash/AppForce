"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api";

type Member = {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
};

type Team = {
  id: string;
  name: string;
  role: string;
  members: Member[];
};

const ASSIGNABLE_ROLES = ["admin", "member", "viewer"];

export function TeamClient() {
  const [team, setTeam] = useState<Team | null>(null);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("member");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    const next = await apiGet<Team>("/team");
    setTeam(next);
  }

  useEffect(() => {
    void load().catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load team"));
  }, []);

  const canManage = team?.role === "owner" || team?.role === "admin";

  async function onAdd(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const next = await apiPost<Team>("/team/members", {
        email,
        display_name: displayName,
        password,
        role,
      });
      setTeam(next);
      setEmail("");
      setDisplayName("");
      setPassword("");
      setRole("member");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not add member");
    } finally {
      setBusy(false);
    }
  }

  async function onRoleChange(memberId: string, nextRole: string) {
    setError(null);
    try {
      setTeam(await apiPatch<Team>(`/team/members/${memberId}`, { role: nextRole }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not change role");
    }
  }

  async function onRemove(memberId: string) {
    setError(null);
    try {
      setTeam(await apiDelete<Team>(`/team/members/${memberId}`));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not remove member");
    }
  }

  return (
    <>
      <h2>Team</h2>
      <p className="muted">
        One local team. Owner and admin manage members. Members can work on projects. Viewers can only read.
      </p>
      {error ? <p className="error">{error}</p> : null}
      {team ? (
        <div className="card">
          <p>
            Team: <strong>{team.name}</strong> · Your role: <strong>{team.role}</strong>
          </p>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Role</th>
                {canManage ? <th>Actions</th> : null}
              </tr>
            </thead>
            <tbody>
              {team.members.map((member) => (
                <tr key={member.id}>
                  <td>{member.display_name}</td>
                  <td>{member.email}</td>
                  <td>
                    {canManage && member.role !== "owner" ? (
                      <select value={member.role} onChange={(event) => void onRoleChange(member.id, event.target.value)}>
                        {ASSIGNABLE_ROLES.map((item) => (
                          <option key={item} value={item}>
                            {item}
                          </option>
                        ))}
                      </select>
                    ) : (
                      member.role
                    )}
                  </td>
                  {canManage ? (
                    <td>
                      {member.role !== "owner" ? (
                        <button type="button" className="secondary" onClick={() => void onRemove(member.id)}>
                          Remove
                        </button>
                      ) : (
                        <span className="muted">Owner</span>
                      )}
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {canManage ? (
        <form className="card auth-settings" onSubmit={onAdd}>
          <h3>Add member</h3>
          <p className="muted">Set an initial password. The member signs in with this email and can change it later.</p>
          <label>
            Display name
            <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} required />
          </label>
          <label>
            Email
            <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
          </label>
          <label>
            Initial password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              minLength={10}
              required
            />
          </label>
          <label>
            Role
            <select value={role} onChange={(event) => setRole(event.target.value)}>
              {ASSIGNABLE_ROLES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={busy}>
            {busy ? "Adding…" : "Add member"}
          </button>
        </form>
      ) : null}
    </>
  );
}
