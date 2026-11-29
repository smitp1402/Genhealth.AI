import Link from "next/link";
import { FileCheck2 } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { API_DOCS_URL } from "@/lib/config";

export function SiteHeader() {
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
        <nav className="flex items-center gap-0.5" aria-label="Main">
          <Link href="/intake" className={buttonVariants({ variant: "ghost" })}>
            Intake
          </Link>
          <Link href="/orders" className={buttonVariants({ variant: "ghost" })}>
            Workbench
          </Link>
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            className={buttonVariants({ variant: "ghost" })}
          >
            API docs
          </a>
        </nav>
      </div>
    </header>
  );
}

export function PageShell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">{children}</main>
    </>
  );
}
