import Link from "next/link";
import { ArrowRight, FileSearch, ScanText, ShieldCheck, Upload } from "lucide-react";

import { ExampleResult } from "@/components/example-result";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";
import { API_DOCS_URL } from "@/lib/config";
import { cn } from "@/lib/utils";

const STEPS = [
  {
    icon: Upload,
    title: "Upload the fax",
    text: "Digital, scanned or mixed PDFs, with one page or many.",
  },
  {
    icon: ScanText,
    title: "The agent reads it",
    text: "It finds the patient and the ordering provider, page by page.",
  },
  {
    icon: FileSearch,
    title: "Every value has a source",
    text: "Each field comes with the text it was read from and its page.",
  },
  {
    icon: ShieldCheck,
    title: "Rules check it",
    text: "Fixed rules test the NPI and the dates before anything is saved.",
  },
] as const;

export default function LandingPage() {
  return (
    <>
      <SiteHeader />
      <main className="flex-1">
        <section className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:gap-16 lg:py-20">
          <div>
            <p className="text-sm font-medium text-primary">
              Order intake for DME suppliers
            </p>
            <h1 className="mt-3 text-3xl font-semibold tracking-tight text-balance sm:text-4xl lg:text-5xl">
              Faxed orders in. Checked data out.
            </h1>
            <p className="mt-4 max-w-xl text-base text-muted-foreground sm:text-lg">
              Upload an order PDF and get the patient name, date of birth,
              ordering provider and NPI. A field that is not in the document
              stays empty. It is never guessed.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/orders"
                className={cn(buttonVariants({ size: "lg" }), "h-11 px-5 text-base")}
              >
                Start
                <ArrowRight aria-hidden="true" />
              </Link>
              <a
                href={API_DOCS_URL}
                target="_blank"
                rel="noreferrer"
                className={cn(
                  buttonVariants({ variant: "outline", size: "lg" }),
                  "h-11 px-5 text-base",
                )}
              >
                View API docs
              </a>
            </div>
          </div>
          <ExampleResult />
        </section>

        <section className="border-t bg-muted/40" aria-labelledby="how-it-works">
          <div className="mx-auto w-full max-w-6xl px-4 py-12 sm:px-6 lg:py-16">
            <h2 id="how-it-works" className="text-xl font-semibold tracking-tight">
              How it works
            </h2>
            <ol className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step, index) => (
                <li key={step.title} className="rounded-xl border bg-card p-4">
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <step.icon className="size-4 text-primary" aria-hidden="true" />
                    Step {index + 1}
                  </div>
                  <h3 className="mt-3 text-sm font-medium">{step.title}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>
      <footer className="border-t">
        <div className="mx-auto w-full max-w-6xl px-4 py-6 text-xs text-muted-foreground sm:px-6">
          Demo project. Do not upload real patient documents.
        </div>
      </footer>
    </>
  );
}
