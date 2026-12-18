"use client";

import { useEffect, useMemo, useState } from "react";

export type Interaction = {
  id: string;
  key: string;
  label: string;
  input_type: string;
  options: string[];
  required: boolean;
  pending: boolean;
};

export type OpenQuestion = {
  id: string;
  title: string;
  body: string;
};

type Props = {
  formId?: string;
  hideSubmit?: boolean;
  interactions: Interaction[];
  openQuestions: OpenQuestion[];
  feedback: string;
  onFeedbackChange: (value: string) => void;
  answers: Record<string, string | string[]>;
  onAnswersChange: (next: Record<string, string | string[]>) => void;
  disabled: boolean;
  onSubmit: () => void;
  busy: boolean;
};

export function InvolvementForm({
  formId = "involvement-form",
  hideSubmit = false,
  interactions,
  openQuestions,
  feedback,
  onFeedbackChange,
  answers,
  onAnswersChange,
  disabled,
  onSubmit,
  busy,
}: Props) {
  const pendingCount = interactions.length + openQuestions.length;
  const [touched, setTouched] = useState<Record<string, boolean>>({});

  const missingRequired = useMemo(() => {
    const missing: string[] = [];
    for (const i of interactions) {
      if (!i.required) continue;
      const v = answers[i.key];
      if (i.input_type === "multi_choice") {
        if (!Array.isArray(v) || v.length === 0) missing.push(i.key);
      } else if (!v || (typeof v === "string" && !v.trim())) {
        missing.push(i.key);
      }
    }
    for (const q of openQuestions) {
      const v = answers[`oq:${q.id}`];
      if (!v || (typeof v === "string" && !v.trim())) missing.push(`oq:${q.id}`);
    }
    return missing;
  }, [answers, interactions, openQuestions]);

  useEffect(() => {
    setTouched({});
  }, [interactions, openQuestions]);

  function setAnswer(key: string, value: string | string[]) {
    onAnswersChange({ ...answers, [key]: value });
  }

  function toggleMulti(key: string, option: string) {
    const current = answers[key];
    const list = Array.isArray(current) ? [...current] : [];
    const idx = list.indexOf(option);
    if (idx >= 0) list.splice(idx, 1);
    else list.push(option);
    setAnswer(key, list);
  }

  return (
    <div className="involvement-panel">
      <header className="involvement-header">
        <div>
          <h3 className="section-title">Your input</h3>
          <p className="section-sub muted">Structured answers for the Analyst agent</p>
        </div>
        {pendingCount > 0 && <span className="chip chip-alert">{pendingCount} open</span>}
      </header>
      {pendingCount === 0 ? (
        <p className="muted">
          Nothing blocking right now. You can still add optional feedback below, or submit the plan
          when requirements look complete.
        </p>
      ) : (
        <p className="muted">
          Answer the prompts below. Use checkboxes or choices when offered — only use feedback for
          extra context.
        </p>
      )}

      <form
        id={formId}
        className="involvement-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (missingRequired.length > 0) {
            const next: Record<string, boolean> = {};
            for (const k of missingRequired) next[k] = true;
            setTouched(next);
            return;
          }
          onSubmit();
        }}
      >
        {interactions.map((field) => (
          <fieldset key={field.id} className="involvement-field">
            <legend>
              {field.label}
              {field.required && <span className="req-star"> *</span>}
            </legend>
            {field.input_type === "single_choice" && field.options.length > 0 ? (
              <div className="choice-group">
                {field.options.map((opt) => (
                  <label key={opt} className="choice-row">
                    <input
                      type="radio"
                      name={field.key}
                      checked={answers[field.key] === opt}
                      disabled={disabled || busy}
                      onChange={() => setAnswer(field.key, opt)}
                    />
                    {opt}
                  </label>
                ))}
              </div>
            ) : field.input_type === "multi_choice" && field.options.length > 0 ? (
              <div className="choice-group">
                {field.options.map((opt) => {
                  const list = answers[field.key];
                  const checked = Array.isArray(list) && list.includes(opt);
                  return (
                    <label key={opt} className="choice-row">
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled || busy}
                        onChange={() => toggleMulti(field.key, opt)}
                      />
                      {opt}
                    </label>
                  );
                })}
              </div>
            ) : field.input_type === "text" ? (
              <input
                type="text"
                value={typeof answers[field.key] === "string" ? answers[field.key] : ""}
                disabled={disabled || busy}
                onChange={(e) => setAnswer(field.key, e.target.value)}
              />
            ) : (
              <textarea
                rows={3}
                value={typeof answers[field.key] === "string" ? answers[field.key] : ""}
                disabled={disabled || busy}
                onChange={(e) => setAnswer(field.key, e.target.value)}
              />
            )}
            {touched[field.key] && missingRequired.includes(field.key) && (
              <p className="error">This answer is required.</p>
            )}
          </fieldset>
        ))}

        {openQuestions.map((q) => {
          const key = `oq:${q.id}`;
          return (
            <fieldset key={q.id} className="involvement-field">
              <legend>
                {q.title}
                <span className="req-star"> *</span>
              </legend>
              <p className="muted">{q.body}</p>
              <textarea
                rows={3}
                value={typeof answers[key] === "string" ? answers[key] : ""}
                disabled={disabled || busy}
                onChange={(e) => setAnswer(key, e.target.value)}
              />
              {touched[key] && missingRequired.includes(key) && (
                <p className="error">This answer is required.</p>
              )}
            </fieldset>
          );
        })}

        <fieldset className="involvement-field feedback-field">
          <legend>Your feedback (optional)</legend>
          <p className="muted">
            Ideas, corrections, or context that does not fit the prompts above.
          </p>
          <textarea
            rows={4}
            value={feedback}
            disabled={disabled || busy}
            placeholder="E.g. prefer mobile-first layout, or integrate with Stripe later…"
            onChange={(e) => onFeedbackChange(e.target.value)}
          />
        </fieldset>

        {!disabled && !hideSubmit && (
          <button type="submit" disabled={busy || (pendingCount === 0 && !feedback.trim())}>
            {busy ? "Analyst is thinking…" : pendingCount > 0 ? "Submit answers" : "Send feedback only"}
          </button>
        )}
      </form>
    </div>
  );
}