import { Check, LoaderCircle } from "lucide-react";

interface ProgressStepsProps {
  steps: readonly string[];
  /** True while more steps may still arrive. The last step then shows as in progress. */
  isRunning: boolean;
}

/** A live list of processing steps: finished ones are ticked, the current one spins. */
export function ProgressSteps({ steps, isRunning }: ProgressStepsProps) {
  if (steps.length === 0) return null;
  return (
    <ol
      className="mt-4 space-y-2 rounded-xl border bg-muted/40 p-4"
      aria-label="Processing steps"
      aria-live="polite"
    >
      {steps.map((step, index) => {
        const isCurrent = isRunning && index === steps.length - 1;
        return (
          <li
            key={`${index}-${step}`}
            className="flex items-start gap-2 text-sm transition-opacity duration-200"
          >
            {isCurrent ? (
              <LoaderCircle
                className="mt-0.5 size-4 shrink-0 animate-spin text-primary"
                aria-hidden="true"
              />
            ) : (
              <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
            )}
            <span className={isCurrent ? "font-medium" : "text-muted-foreground"}>
              {step}
              {isCurrent ? <span className="sr-only"> (in progress)</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
