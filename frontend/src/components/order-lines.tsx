import type { Diagnosis, OrderItem } from "@/lib/types";

interface OrderLinesProps {
  items: OrderItem[] | null;
  diagnoses: Diagnosis[] | null;
}

function Source({ page, verified }: { page: number; verified: boolean }) {
  return (
    <span className="shrink-0 text-xs text-muted-foreground">
      Page {page}
      {verified ? "" : ", scanned"}
    </span>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border bg-card">
      <h2 className="border-b px-4 py-3 text-sm font-medium">{title}</h2>
      <ul className="divide-y">{children}</ul>
    </section>
  );
}

/** Read-only lists read from the document: ordered items and diagnosis codes. */
export function OrderLines({ items, diagnoses }: OrderLinesProps) {
  const hasItems = items !== null && items.length > 0;
  const hasDiagnoses = diagnoses !== null && diagnoses.length > 0;
  if (!hasItems && !hasDiagnoses) return null;

  return (
    <div className="mt-6 grid gap-3 lg:grid-cols-2">
      {hasItems ? (
        <Section title="Ordered items">
          {items.map((item, index) => (
            <li key={`${item.code}-${index}`} className="flex items-start gap-3 px-4 py-3">
              <span className="w-16 shrink-0 font-mono text-sm">{item.code}</span>
              <div className="min-w-0 flex-1">
                <p className="break-words text-sm">{item.description ?? "No description"}</p>
                <p className="text-xs text-muted-foreground">
                  {[
                    item.side ? `Side ${item.side}` : null,
                    item.quantity !== null ? `Quantity ${item.quantity}` : null,
                  ]
                    .filter(Boolean)
                    .join(" · ") || "No side or quantity"}
                </p>
              </div>
              <Source page={item.page} verified={item.verified} />
            </li>
          ))}
        </Section>
      ) : null}
      {hasDiagnoses ? (
        <Section title="Diagnosis codes">
          {diagnoses.map((diagnosis) => (
            <li key={diagnosis.code} className="flex items-start gap-3 px-4 py-3">
              <span className="w-16 shrink-0 font-mono text-sm">{diagnosis.code}</span>
              <p className="min-w-0 flex-1 break-words text-sm">
                {diagnosis.description ?? "No description"}
              </p>
              <Source page={diagnosis.page} verified={diagnosis.verified} />
            </li>
          ))}
        </Section>
      ) : null}
    </div>
  );
}
