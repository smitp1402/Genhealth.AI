import { Badge } from "@/components/ui/badge";
import type { Confidence, FieldStatus, OrderStatus, ReviewState } from "@/lib/types";
import { cn } from "@/lib/utils";

const TONE = {
  good: "border-success/40 text-success",
  warn: "border-warning/40 text-warning",
  bad: "border-destructive/40 text-destructive",
  neutral: "text-muted-foreground",
} as const;

type Tone = keyof typeof TONE;

function ToneBadge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <Badge variant="outline" className={cn("whitespace-nowrap", TONE[tone])}>
      {children}
    </Badge>
  );
}

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  return status === "valid" ? (
    <ToneBadge tone="good">Valid</ToneBadge>
  ) : (
    <ToneBadge tone="warn">Incomplete</ToneBadge>
  );
}

export function ReviewBadge({ state }: { state: ReviewState }) {
  return state === "confirmed" ? (
    <ToneBadge tone="neutral">Reviewed</ToneBadge>
  ) : (
    <ToneBadge tone="warn">Needs review</ToneBadge>
  );
}

const FIELD_STATUS: Record<FieldStatus, { label: string; tone: Tone }> = {
  ok: { label: "Passed checks", tone: "good" },
  missing: { label: "Missing", tone: "warn" },
  invalid: { label: "Failed check", tone: "bad" },
  conflict: { label: "Conflict", tone: "bad" },
  unsupported: { label: "No evidence", tone: "bad" },
};

export function FieldStatusBadge({ status }: { status: FieldStatus }) {
  const { label, tone } = FIELD_STATUS[status];
  return <ToneBadge tone={tone}>{label}</ToneBadge>;
}

const CONFIDENCE_TONE: Record<Confidence, Tone> = { high: "good", medium: "warn", low: "bad" };

export function ConfidenceBadge({ confidence }: { confidence: Confidence | null }) {
  if (confidence === null) return null;
  return <ToneBadge tone={CONFIDENCE_TONE[confidence]}>{confidence} confidence</ToneBadge>;
}
