export const FIELD_NAMES = [
  "patient_first_name",
  "patient_last_name",
  "patient_dob",
  "provider_name",
  "provider_npi",
] as const;

export type FieldName = (typeof FIELD_NAMES)[number];

export const FIELD_LABELS: Record<FieldName, string> = {
  patient_first_name: "Patient first name",
  patient_last_name: "Patient last name",
  patient_dob: "Date of birth",
  provider_name: "Ordering provider",
  provider_npi: "Provider NPI",
};

export type Confidence = "high" | "medium" | "low";
export type FieldStatus = "ok" | "missing" | "invalid" | "conflict" | "unsupported";
export type OrderStatus = "valid" | "incomplete";
export type ReviewState = "pending" | "confirmed";

export interface FieldResult {
  value: string | null;
  raw_text: string | null;
  evidence: string | null;
  page: number | null;
  confidence: Confidence | null;
  status: FieldStatus;
  reasons: string[];
  source: "document" | "manual";
}

export interface OrderItem {
  code: string;
  description: string | null;
  side: string | null;
  quantity: number | null;
  page: number;
  /** True when the code was found in the page's text layer; false on scanned pages. */
  verified: boolean;
}

export interface Diagnosis {
  code: string;
  description: string | null;
  page: number;
  verified: boolean;
}

export type OrderValues = Record<FieldName, string | null>;

export interface Order extends OrderValues {
  id: string;
  status: OrderStatus;
  review_state: ReviewState;
  reviewed_at: string | null;
  fields: Partial<Record<FieldName, FieldResult>>;
  issues: string[];
  items: OrderItem[] | null;
  diagnoses: Diagnosis[] | null;
  source_filename: string | null;
  page_count: number | null;
  created_at: string;
  updated_at: string;
}

export interface PageMeta {
  total: number;
  page: number;
  limit: number;
}

export interface ApiEnvelope<T> {
  success: boolean;
  data: T | null;
  error: string | null;
  meta: PageMeta | null;
}
