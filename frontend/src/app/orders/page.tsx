"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { FileUp, Inbox, Plus } from "lucide-react";

import { DeleteButton } from "@/components/delete-button";
import { Notice } from "@/components/notice";
import { PageShell } from "@/components/site-header";
import { OrderStatusBadge, ReviewBadge } from "@/components/status-badges";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { deleteOrder, errorMessage, listOrders } from "@/lib/api";
import type { Order, PageMeta } from "@/lib/types";

const PAGE_SIZE = 10;

function patientName(order: Order): string {
  const name = [order.patient_first_name, order.patient_last_name].filter(Boolean).join(" ");
  return name || "Patient name missing";
}

function OrderRow({
  order,
  isBusy,
  onDelete,
}: {
  order: Order;
  isBusy: boolean;
  onDelete: () => void;
}) {
  const name = patientName(order);
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 transition-colors duration-150 hover:bg-muted/40">
      <Link
        href={`/orders/review?id=${encodeURIComponent(order.id)}`}
        className="min-w-0 flex-1 basis-56 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <p className="truncate text-sm font-medium">{name}</p>
        <p className="truncate text-xs text-muted-foreground">
          {order.patient_dob ? `Born ${order.patient_dob}` : "Date of birth missing"}
          {" · "}
          {order.provider_name ?? "Provider missing"}
          {order.provider_npi ? ` · NPI ${order.provider_npi}` : ""}
        </p>
      </Link>
      <div className="flex items-center gap-1.5">
        <OrderStatusBadge status={order.status} />
        <ReviewBadge state={order.review_state} />
      </div>
      <DeleteButton label={`order for ${name}`} disabled={isBusy} onConfirm={onDelete} />
    </li>
  );
}

export default function WorkbenchPage() {
  const [page, setPage] = useState(1);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Changing `page` or `reloadKey` fetches the list again.
  useEffect(() => {
    let isCurrent = true;
    listOrders(page, PAGE_SIZE)
      .then((result) => {
        if (!isCurrent) return;
        setOrders(result.orders);
        setMeta(result.meta);
        setError(null);
      })
      .catch((caught: unknown) => {
        if (isCurrent) setError(errorMessage(caught));
      });
    return () => {
      isCurrent = false;
    };
  }, [page, reloadKey]);

  const reload = () => setReloadKey((key) => key + 1);

  async function remove(order: Order) {
    setBusyId(order.id);
    try {
      await deleteOrder(order.id);
      const isLastOnPage = orders?.length === 1 && page > 1;
      if (isLastOnPage) setPage(page - 1);
      else reload();
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      setBusyId(null);
    }
  }

  const pageCount = meta ? Math.max(1, Math.ceil(meta.total / meta.limit)) : 1;

  return (
    <PageShell>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Workbench</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {meta ? `${meta.total} order${meta.total === 1 ? "" : "s"}` : "All orders, newest first"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/orders/new" className={buttonVariants({ variant: "outline" })}>
            <Plus aria-hidden="true" />
            New order
          </Link>
          <Link href="/intake" className={buttonVariants()}>
            <FileUp aria-hidden="true" />
            Upload document
          </Link>
        </div>
      </div>

      {error ? (
        <Notice tone="error" className="mt-6">
          {error}{" "}
          <button
            type="button"
            className="rounded underline underline-offset-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            onClick={reload}
          >
            Try again
          </button>
        </Notice>
      ) : null}

      <div className="mt-6 overflow-hidden rounded-xl border">
        {orders === null && !error ? (
          <ul aria-busy="true" aria-label="Loading orders" className="divide-y">
            {[0, 1, 2].map((row) => (
              <li key={row} className="space-y-2 px-4 py-3">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3 w-64 max-w-full" />
              </li>
            ))}
          </ul>
        ) : null}

        {orders !== null && orders.length === 0 ? (
          <div className="flex flex-col items-start gap-2 p-6">
            <Inbox className="size-5 text-muted-foreground" aria-hidden="true" />
            <p className="text-sm font-medium">No orders yet</p>
            <p className="text-sm text-muted-foreground">
              Upload a faxed order, or create one by hand.
            </p>
          </div>
        ) : null}

        {orders !== null && orders.length > 0 ? (
          <ul className="divide-y">
            {orders.map((order) => (
              <OrderRow
                key={order.id}
                order={order}
                isBusy={busyId === order.id}
                onDelete={() => void remove(order)}
              />
            ))}
          </ul>
        ) : null}
      </div>

      {meta && pageCount > 1 ? (
        <nav className="mt-4 flex items-center justify-between gap-3" aria-label="Pages">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <span className="text-sm text-muted-foreground">
            Page {page} of {pageCount}
          </span>
          <Button variant="outline" disabled={page >= pageCount} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </nav>
      ) : null}
    </PageShell>
  );
}
