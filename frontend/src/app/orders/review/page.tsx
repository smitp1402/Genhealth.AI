"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Notice } from "@/components/notice";
import { OrderReview } from "@/components/order-review";
import { PageShell } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";

function ReviewFromQuery() {
  const orderId = useSearchParams().get("id");
  if (!orderId) {
    return (
      <>
        <Notice tone="error">No order was selected.</Notice>
        <Link href="/orders" className={buttonVariants({ variant: "outline", className: "mt-4" })}>
          Back to workbench
        </Link>
      </>
    );
  }
  // The key resets the screen's state when another order is opened.
  return <OrderReview key={orderId} orderId={orderId} />;
}

export default function ReviewPage() {
  return (
    <PageShell>
      <Suspense fallback={null}>
        <ReviewFromQuery />
      </Suspense>
    </PageShell>
  );
}
