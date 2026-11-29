import { FIELD_NAMES, type FieldName, type Order, type OrderValues } from "@/lib/types";

export type FormValues = Record<FieldName, string>;

export const EMPTY_FORM: FormValues = {
  patient_first_name: "",
  patient_last_name: "",
  patient_dob: "",
  provider_name: "",
  provider_npi: "",
};

/** The values shown in the form: the saved value, or what was read when a check failed. */
export function formFromOrder(order: Order): FormValues {
  const entries = FIELD_NAMES.map((name) => {
    const saved = order[name];
    if (saved !== null) return [name, saved] as const;
    // A date that failed its check cannot be shown in a date input; the evidence shows it.
    const asRead = name === "patient_dob" ? null : order.fields[name]?.value;
    return [name, asRead ?? ""] as const;
  });
  return Object.fromEntries(entries) as FormValues;
}

function toValue(text: string): string | null {
  const trimmed = text.trim();
  return trimmed === "" ? null : trimmed;
}

export function toOrderValues(form: FormValues): OrderValues {
  const entries = FIELD_NAMES.map((name) => [name, toValue(form[name])] as const);
  return Object.fromEntries(entries) as OrderValues;
}

/** Only the fields whose value differs from the starting form. */
export function changedValues(start: FormValues, current: FormValues): Partial<OrderValues> {
  const entries = FIELD_NAMES.filter((name) => toValue(start[name]) !== toValue(current[name])).map(
    (name) => [name, toValue(current[name])] as const,
  );
  return Object.fromEntries(entries) as Partial<OrderValues>;
}
