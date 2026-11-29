"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, LoaderCircle } from "lucide-react";

import { DeleteButton } from "@/components/delete-button";
import { FieldEditor } from "@/components/field-editor";
import { Notice } from "@/components/notice";
import { OrderLines } from "@/components/order-lines";
import { OrderStatusBadge, ReviewBadge } from "@/components/status-badges";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { confirmOrder, deleteOrder, errorMessage, getOrder, updateOrder } from "@/lib/api";
import { type FormValues, changedValues, formFromOrder } from "@/lib/order-values";
import { FIELD_NAMES, type Order } from "@/lib/types";

type Action = "save" | "confirm" | "delete";

function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading order" className="grid gap-3 sm:grid-cols-2">
      {FIELD_NAMES.map((name) => (
        <div key={name} className="space-y-3 rounded-xl border p-4">
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-3 w-48 max-w-full" />
        </div>
      ))}
    </div>
  );
}

/** Review screen: each field next to its evidence, with save, confirm and delete. */
export function OrderReview({ orderId }: { orderId: string }) {
  const router = useRouter();
  const [order, setOrder] = useState<Order | null>(null);
  const [start, setStart] = useState<FormValues | null>(null);
  const [form, setForm] = useState<FormValues | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [action, setAction] = useState<Action | null>(null);

  function show(next: Order) {
    const values = formFromOrder(next);
    setOrder(next);
    setStart(values);
    setForm(values);
  }

  useEffect(() => {
    let isCurrent = true;
    getOrder(orderId)
      .then((loaded) => {
        if (isCurrent) show(loaded);
      })
      .catch((caught: unknown) => {
        if (isCurrent) setLoadError(errorMessage(caught));
      });
    return () => {
      isCurrent = false;
    };
  }, [orderId]);

  async function run(kind: Action, work: () => Promise<string | null>) {
    if (action) return;
    setAction(kind);
    setActionError(null);
    setMessage(null);
    try {
      setMessage(await work());
    } catch (caught: unknown) {
      setActionError(errorMessage(caught));
    } finally {
      setAction(null);
    }
  }

  if (loadError) {
    return (
      <>
        <Notice tone="error">{loadError}</Notice>
        <Link href="/orders" className={buttonVariants({ variant: "outline", className: "mt-4" })}>
          Back to workbench
        </Link>
      </>
    );
  }
  if (!order || !start || !form) return <Loading />;

  const changes = changedValues(start, form);
  const isDirty = Object.keys(changes).length > 0;
  const isBusy = action !== null;
  const title =
    [order.patient_first_name, order.patient_last_name].filter(Boolean).join(" ") || "Order";

  return (
    <>
      <Link
        href="/orders"
        className="inline-flex items-center gap-1 rounded-md text-sm text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Workbench
      </Link>

      <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="mt-1 truncate text-sm text-muted-foreground">
            {order.source_filename
              ? `From ${order.source_filename}, ${order.page_count ?? "?"} page(s)`
              : "Entered by hand"}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <OrderStatusBadge status={order.status} />
          <ReviewBadge state={order.review_state} />
          <DeleteButton
            label="this order"
            disabled={isBusy}
            onConfirm={() =>
              void run("delete", async () => {
                await deleteOrder(order.id);
                router.push("/orders");
                return null;
              })
            }
          />
        </div>
      </div>

      {order.status === "incomplete" ? (
        <p className="mt-4 max-w-3xl text-sm text-muted-foreground">
          This order is incomplete. Check the fields marked below against the document, correct
          them if you can, and save. A value is never filled in for you.
        </p>
      ) : null}

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        {FIELD_NAMES.map((name) => (
          <FieldEditor
            key={name}
            name={name}
            value={form[name]}
            disabled={isBusy}
            result={order.fields[name]}
            changed={name in changes}
            onChange={(value) => setForm({ ...form, [name]: value })}
          />
        ))}
      </div>

      <OrderLines items={order.items} diagnoses={order.diagnoses} />

      {actionError ? (
        <Notice tone="error" className="mt-4">
          {actionError}
        </Notice>
      ) : null}
      {message && !actionError ? (
        <Notice tone="success" className="mt-4">
          {message}
        </Notice>
      ) : null}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button
          key="save"
          size="lg"
          variant={isDirty ? "default" : "outline"}
          disabled={!isDirty || isBusy}
          onClick={() =>
            void run("save", async () => {
              show(await updateOrder(order.id, changes));
              return "Changes saved. The checks ran again.";
            })
          }
        >
          {action === "save" ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save changes
        </Button>
        {order.review_state === "pending" ? (
          <Button
            key="confirm"
            size="lg"
            variant={isDirty ? "outline" : "default"}
            disabled={isDirty || isBusy}
            onClick={() =>
              void run("confirm", async () => {
                show(await confirmOrder(order.id));
                return "Review confirmed.";
              })
            }
          >
            {action === "confirm" ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : null}
            Confirm review
          </Button>
        ) : null}
        {isDirty ? (
          <Button key="reset" size="lg" variant="ghost" disabled={isBusy} onClick={() => setForm(start)}>
            Discard changes
          </Button>
        ) : null}
      </div>
      {order.review_state === "pending" && isDirty ? (
        <p className="mt-2 text-xs text-muted-foreground">Save your changes before you confirm.</p>
      ) : null}
    </>
  );
}
