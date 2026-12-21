"use client";

import { ProgressIndicator, ProgressStep } from "@carbon/react";

export type FlowStep = {
  label: string;
  state: "complete" | "current" | "incomplete" | "invalid";
};

export function FlowSteps({ label, steps }: { label: string; steps: FlowStep[] }) {
  const currentIndex = Math.max(
    0,
    steps.findIndex((step) => step.state === "current" || step.state === "invalid"),
  );

  return (
    <div className="flow-steps" aria-label={label}>
      <ProgressIndicator currentIndex={currentIndex} spaceEqually>
        {steps.map((step) => (
          <ProgressStep
            key={step.label}
            label={step.label}
            complete={step.state === "complete"}
            current={step.state === "current"}
            invalid={step.state === "invalid"}
          />
        ))}
      </ProgressIndicator>
    </div>
  );
}
