import { FIELD_NAMES, type FieldName, type Order, type OrderValues } from "@/lib/types";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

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
    // A value that failed its check is not saved in the order, so show what was read.
    // A date input can only show an ISO date; other text stays visible in the evidence.
    const asRead = order.fields[name]?.value ?? "";
    const canShow = name !== "patient_dob" || ISO_DATE.test(asRead);
    return [name, canShow ? asRead : ""] as const;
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
