import { ModelsClient } from "../../models/models-client";
import { apiGet } from "@/lib/api-server";

type Models = {
  primary_provider: string;
  fallback_provider: string;
  classes: { name: string; primary_model: string; fallback_model: string }[];
  anthropic_api_key_set: boolean;
  openai_api_key_set: boolean;
};

export default async function SettingsModelsPage() {
  let models: Models | null = null;
  let error: string | null = null;
  try {
    models = await apiGet<Models>("/models");
  } catch (e) {
    error = e instanceof Error ? e.message : "API error";
  }

  return (
    <>
      <h2>AI Models</h2>
      {error && <p className="error">{error}</p>}
      {models && (
        <>
          <div className="card">
            <p>
              Primary: <strong>{models.primary_provider}</strong> · Fallback:{" "}
              <strong>{models.fallback_provider}</strong>
            </p>
            <table>
              <thead>
                <tr>
                  <th>Class</th>
                  <th>Primary model</th>
                  <th>Fallback model</th>
                </tr>
              </thead>
              <tbody>
                {models.classes.map((c) => (
                  <tr key={c.name}>
                    <td>{c.name}</td>
                    <td>{c.primary_model}</td>
                    <td>{c.fallback_model}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted" style={{ marginTop: "1rem" }}>
              Anthropic key: {models.anthropic_api_key_set ? "set" : "not set"} · OpenAI key:{" "}
              {models.openai_api_key_set ? "set" : "not set"}
            </p>
          </div>
          <ModelsClient anthropicSet={models.anthropic_api_key_set} />
        </>
      )}
    </>
  );
}
