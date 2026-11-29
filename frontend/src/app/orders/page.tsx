import { Inbox } from "lucide-react";

import { SiteHeader } from "@/components/site-header";

export default function OrdersPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-semibold tracking-tight">Orders</h1>
        <div className="mt-6 flex flex-col items-start gap-2 rounded-xl border border-dashed p-6">
          <Inbox className="size-5 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm font-medium">No orders yet</p>
          <p className="text-sm text-muted-foreground">
            PDF upload is added in the next build step.
          </p>
        </div>
      </main>
    </>
  );
}
