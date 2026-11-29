"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FileCheck2, LogOut } from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { API_DOCS_URL } from "@/lib/config";
import { clearSession, useSession } from "@/lib/session";

export function SiteHeader() {
  const state = useSession();

  return (
    <header className="border-b">
      <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between gap-2 px-4 sm:px-6">
        <Link
          href="/"
          className="flex shrink-0 items-center gap-2 rounded-md text-sm font-semibold outline-none transition-colors hover:text-primary focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <FileCheck2 className="size-5 text-primary" aria-hidden="true" />
          <span className="hidden sm:inline">Order Intake</span>
        </Link>
        <nav className="flex min-w-0 items-center gap-0.5" aria-label="Main">
          {state.status === "signed-in" ? (
            <>
              <Link href="/intake" className={buttonVariants({ variant: "ghost" })}>
                Intake
              </Link>
              <Link href="/orders" className={buttonVariants({ variant: "ghost" })}>
                Workbench
              </Link>
            </>
          ) : null}
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className={buttonVariants({ variant: "ghost" })}
          >
            API docs
          </a>
          {state.status === "signed-in" ? (
            <>
              <span
                className="ml-2 hidden max-w-48 truncate text-xs text-muted-foreground md:inline"
                title={state.session.email}
              >
                {state.session.email}
              </span>
              <Button
                key="sign-out"
                variant="ghost"
                size="icon"
                aria-label={`Sign out ${state.session.email}`}
                onClick={clearSession}
              >
                <LogOut aria-hidden="true" />
              </Button>
            </>
          ) : null}
          {state.status === "signed-out" ? (
            <Link href="/sign-in" className={buttonVariants({ variant: "outline" })}>
              Sign in
            </Link>
          ) : null}
        </nav>
      </div>
    </header>
  );
}

/** Page frame for screens that need a signed-in user. Others are sent to the sign-in page. */
export function PageShell({ children }: { children: React.ReactNode }) {
  const state = useSession();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (state.status === "signed-out") {
      const next = `${pathname}${window.location.search}`;
      router.replace(`/sign-in?next=${encodeURIComponent(next)}`);
    }
  }, [state.status, pathname, router]);

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {state.status === "signed-in" ? (
          children
        ) : (
          <div aria-busy="true" aria-label="Loading" className="space-y-3">
            <Skeleton className="h-7 w-48" />
            <Skeleton className="h-4 w-80 max-w-full" />
          </div>
        )}
      </main>
    </>
  );
}
