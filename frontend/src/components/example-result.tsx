import { CircleAlert, CircleCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";

type ExampleField = {
  label: string;
  value: string;
  source: string;
  ok: boolean;
  note?: string;
};

const EXAMPLE_FIELDS: readonly ExampleField[] = [
  { label: "Patient first name", value: "Marie", source: "Page 1", ok: true },
  { label: "Patient last name", value: "Curie", source: "Page 1", ok: true },
  { label: "Date of birth", value: "1900-12-05", source: "Pages 1 and 2", ok: true },
  { label: "Ordering provider", value: "Arjun Raj", source: "Page 1", ok: true },
  {
    label: "Provider NPI",
    value: "9182734556",
    source: "Page 1",
    ok: false,
    note: "Check digit does not match",
  },
];

/** A static preview of what one processed fax looks like. */
export function ExampleResult() {
  return (
    <figure className="rounded-xl border bg-card text-card-foreground">
      <figcaption className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">Example result</p>
          <p className="truncate text-xs text-muted-foreground">
            Test fax, 4 scanned pages
          </p>
        </div>
        <Badge variant="outline" className="border-warning/40 text-warning">
          Incomplete
        </Badge>
      </figcaption>
      <dl className="divide-y">
        {EXAMPLE_FIELDS.map((field) => (
          <div key={field.label} className="flex items-start gap-3 px-4 py-3">
            {field.ok ? (
              <CircleCheck
                className="mt-0.5 size-4 shrink-0 text-success"
                aria-hidden="true"
              />
            ) : (
              <CircleAlert
                className="mt-0.5 size-4 shrink-0 text-warning"
                aria-hidden="true"
              />
            )}
            <div className="min-w-0 flex-1">
              <dt className="text-xs text-muted-foreground">{field.label}</dt>
              <dd className="truncate font-mono text-sm">{field.value}</dd>
              {field.note ? (
                <p className="mt-0.5 text-xs text-warning">{field.note}</p>
              ) : null}
            </div>
            <span className="shrink-0 text-xs text-muted-foreground">
              {field.source}
            </span>
          </div>
        ))}
      </dl>
    </figure>
  );
}
