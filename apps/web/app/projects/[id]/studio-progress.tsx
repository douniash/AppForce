"use client";

import { formatCostDual } from "@/lib/format-cost";

export type InvolvementProgress = {
  pending_count: number;
  completed_count: number;
  total_prompts: number;
  percent_complete: number;
  percent_remaining: number;
  rounds_submitted: number;
  current_step: number;
  current_focus: string | null;
  pending_labels: string[];
  requirements_captured: number;
};

const PHASE_LABEL: Record<string, string> = {
  draft: "Draft",
  requirements: "Requirements interview",
  awaiting_plan_approval: "Plan awaiting your approval",
  planned: "Plan approved — ready for build (P3)",
  running: "Execution in progress",
  paused: "Paused",
  blocked: "Blocked",
  ready_for_review: "Ready for review",
  completed: "Completed",
  archived: "Archived",
  failed: "Failed",
};

type Props = {
  projectStatus: string;
  versionStatus: string;
  canSubmit: boolean;
  progress: InvolvementProgress;
  budgetEur: number;
  costMonthEur: number;
  costActualEur: number;
};

export function StudioProgress({
  projectStatus,
  versionStatus,
  canSubmit,
  progress,
  budgetEur,
  costMonthEur,
  costActualEur,
}: Props) {
  const budgetUsed =
    budgetEur > 0 ? Math.min(100, Math.round((costMonthEur / budgetEur) * 1000) / 10) : 0;
  const phase =
    PHASE_LABEL[projectStatus] ??
    projectStatus.replaceAll("_", " ");

  const hasPrompts = progress.total_prompts > 0;
  const allDone = hasPrompts && progress.pending_count === 0;

  return (
    <div className="studio-progress card glass">
      <div className="studio-progress-main">
        <div
          className="progress-ring"
          style={{ "--p": progress.percent_complete } as React.CSSProperties}
          aria-label={`${progress.percent_complete}% of prompts answered`}
        >
          <span className="progress-ring-value">{Math.round(progress.percent_complete)}%</span>
          <span className="progress-ring-caption">answered</span>
        </div>
        <div className="studio-progress-copy">
          <p className="studio-progress-phase">{phase}</p>
          <p className="muted studio-progress-stats">
            <strong>{progress.completed_count}</strong> of <strong>{progress.total_prompts}</strong>{" "}
            prompts done
            {progress.percent_remaining > 0 && hasPrompts && (
              <>
                {" "}
                · <strong>{progress.percent_remaining}%</strong> left for your involvement
              </>
            )}
          </p>
          <p className="muted studio-progress-stats">
            Interview rounds you submitted: <strong>{progress.rounds_submitted}</strong> · Requirements
            captured: <strong>{progress.requirements_captured}</strong>
          </p>
          <p className="studio-cost-strip">
            <span>
              AI this month: <strong>{formatCostDual(costMonthEur)}</strong>
            </span>
            <span className="muted">
              All time: {formatCostDual(costActualEur)} · Budget {formatCostDual(budgetEur)} (
              {budgetUsed}% used this month)
            </span>
          </p>
          {progress.pending_count > 0 && progress.current_focus && (
            <p className="studio-current-focus">
              Now · step {progress.current_step} of {progress.total_prompts}:{" "}
              <span>{progress.current_focus}</span>
            </p>
          )}
          {allDone && versionStatus === "open" && !canSubmit && (
            <p className="studio-current-focus ok">
              All prompts answered — keep chatting or add requirements until you can submit the plan.
            </p>
          )}
          {allDone && canSubmit && (
            <p className="studio-current-focus ok">
              Involvement complete — you can submit for plan approval.
            </p>
          )}
          {!hasPrompts && progress.pending_count === 0 && (
            <p className="muted">No structured prompts yet — use Your action to start the interview.</p>
          )}
        </div>
      </div>
      {progress.pending_labels.length > 0 && (
        <div className="studio-progress-queue">
          <p className="queue-title">Waiting for you ({progress.pending_count})</p>
          <ol className="queue-list">
            {progress.pending_labels.map((label, i) => (
              <li key={`${i}-${label}`}>{label}</li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}