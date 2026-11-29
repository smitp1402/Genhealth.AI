import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfidenceBadge, FieldStatusBadge } from "@/components/status-badges";
import { FIELD_LABELS, type FieldName, type FieldResult } from "@/lib/types";

const NPI_DIGITS = 10;

interface FieldEditorProps {
  name: FieldName;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  /** The last checked result for this field. Omit it for a new order. */
  result?: FieldResult;
  /** True when the user changed the value and has not saved it yet. */
  changed?: boolean;
}

function inputProps(name: FieldName): React.ComponentProps<"input"> {
  if (name === "patient_dob") return { type: "date" };
  if (name === "provider_npi") {
    return { inputMode: "numeric", maxLength: 20, placeholder: `${NPI_DIGITS} digits` };
  }
  return { maxLength: name === "provider_name" ? 200 : 100 };
}

/** One order field: its input and, when it came from a document, the evidence beside it. */
export function FieldEditor({ name, value, onChange, disabled, result, changed }: FieldEditorProps) {
  const id = `field-${name}`;
  const fromDocument = result?.source === "document";

  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor={id}>{FIELD_LABELS[name]}</Label>
        {result ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {changed ? (
              <span className="text-xs text-muted-foreground">Not saved</span>
            ) : (
              <>
                <ConfidenceBadge confidence={result.confidence} />
                <FieldStatusBadge status={result.status} />
              </>
            )}
          </div>
        ) : null}
      </div>

      <Input
        id={id}
        className="mt-2 font-mono"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        aria-describedby={result ? `${id}-notes` : undefined}
        {...inputProps(name)}
      />

      {result ? (
        <div id={`${id}-notes`} className="mt-3 space-y-2 text-xs">
          {result.reasons.map((reason) => (
            <p key={reason} className="text-muted-foreground">
              {reason}
            </p>
          ))}
          {result.raw_text ? (
            <figure className="border-l-2 border-primary/40 pl-3">
              <blockquote className="break-words font-mono">{result.raw_text}</blockquote>
              <figcaption className="mt-1 text-muted-foreground">
                {fromDocument ? "Read from the document" : "Originally read from the document"}
                {result.page !== null ? `, page ${result.page}` : ""}
                {result.evidence ? ` (${result.evidence})` : ""}
              </figcaption>
            </figure>
          ) : null}
          {result.source === "manual" ? (
            <p className="text-muted-foreground">
              {result.raw_text ? "Corrected by a person." : "Entered by a person."}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
