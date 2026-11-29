"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { LoaderCircle } from "lucide-react";

import { FieldEditor } from "@/components/field-editor";
import { Notice } from "@/components/notice";
import { PageShell } from "@/components/site-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { createOrder, errorMessage } from "@/lib/api";
import { EMPTY_FORM, type FormValues, toOrderValues } from "@/lib/order-values";
import { FIELD_NAMES } from "@/lib/types";

export default function NewOrderPage() {
  const router = useRouter();
  const [form, setForm] = useState<FormValues>(EMPTY_FORM);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (isSaving) return;
    setIsSaving(true);
    setError(null);
    try {
      const order = await createOrder(toOrderValues(form));
      router.push(`/orders/review?id=${encodeURIComponent(order.id)}`);
      // Leave a clean form behind, in case the browser shows this page again on "back".
      setForm(EMPTY_FORM);
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <PageShell>
      <h1 className="text-2xl font-semibold tracking-tight">New order</h1>
      <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
        Enter what you have. Empty fields are allowed; the order is saved as incomplete until all
        five fields pass their checks.
      </p>

      <form onSubmit={save} className="mt-6 max-w-3xl">
        <div className="grid gap-3 sm:grid-cols-2">
          {FIELD_NAMES.map((name) => (
            <FieldEditor
              key={name}
              name={name}
              value={form[name]}
              disabled={isSaving}
              onChange={(value) => setForm({ ...form, [name]: value })}
            />
          ))}
        </div>

        {error ? (
          <Notice tone="error" className="mt-4">
            {error}
          </Notice>
        ) : null}

        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="submit" size="lg" disabled={isSaving}>
            {isSaving ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {isSaving ? "Saving" : "Create order"}
          </Button>
          <Link href="/orders" className={buttonVariants({ variant: "ghost", size: "lg" })}>
            Cancel
          </Link>
        </div>
      </form>
    </PageShell>
  );
}
