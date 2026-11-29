import Link from "next/link";
import { FileCheck2 } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { API_DOCS_URL } from "@/lib/config";

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="flex items-center gap-2 rounded-md text-sm font-semibold outline-none transition-colors hover:text-primary focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <FileCheck2 className="size-5 text-primary" aria-hidden="true" />
          Order Intake
        </Link>
        <nav className="flex items-center gap-1" aria-label="Main">
          <Link href="/orders" className={buttonVariants({ variant: "ghost" })}>
            Orders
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
