"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FileUp, LoaderCircle } from "lucide-react";

import { Notice } from "@/components/notice";
import { ProgressSteps } from "@/components/progress-steps";
import { PageShell } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { MAX_UPLOAD_MB, checkUploadFile, errorMessage, uploadOrderWithSteps } from "@/lib/api";
import { cn } from "@/lib/utils";

const STEPS = [
  "Check the file and read its pages",
  "The agent reads the document and finds the five fields",
  "Rules check each value against its evidence",
  "The order is saved and waits for your review",
] as const;

export default function IntakePage() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [steps, setSteps] = useState<string[]>([]);

  function choose(candidate: File | undefined) {
    if (!candidate) return;
    const problem = checkUploadFile(candidate);
    setError(problem);
    setSteps([]);
    setFile(problem ? null : candidate);
  }

  async function submit() {
    if (!file || isUploading) return;
    setIsUploading(true);
    setError(null);
    setSteps(["Uploading the file"]);
    try {
      const order = await uploadOrderWithSteps(file, (message) =>
        setSteps((current) => [...current, message]),
      );
      router.push(`/orders/review?id=${encodeURIComponent(order.id)}`);
      // Leave a clean page behind. The browser can keep this page in memory and show it again
      // on "back"; without this it came back still busy, with the finished steps on it.
      setFile(null);
      setSteps([]);
      if (inputRef.current) inputRef.current.value = "";
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <PageShell>
      <div className="grid gap-8 lg:grid-cols-[1.4fr_1fr]">
        <section aria-labelledby="intake-title">
          <h1 id="intake-title" className="text-2xl font-semibold tracking-tight">
            Intake a faxed order
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload one order PDF. You review every field before the order counts as checked.
          </p>

          <label
            htmlFor="order-file"
            onDragOver={(event) => {
              event.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setIsDragging(false);
              if (!isUploading) choose(event.dataTransfer.files[0]);
            }}
            className={cn(
              "mt-6 flex cursor-pointer flex-col items-start gap-2 rounded-xl border border-dashed p-6 transition-colors duration-200",
              "hover:border-primary/60 hover:bg-muted/40 has-focus-visible:border-ring has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
              isDragging && "border-primary bg-muted/60",
              isUploading && "pointer-events-none opacity-60",
            )}
          >
            <FileUp className="size-6 text-primary" aria-hidden="true" />
            <span className="text-sm font-medium">
              {file ? file.name : "Choose a PDF or drop it here"}
            </span>
            <span className="text-xs text-muted-foreground">
              {file
                ? `${(file.size / 1024 / 1024).toFixed(2)} MB`
                : `PDF only, up to ${MAX_UPLOAD_MB} MB. Scanned and multi-page files are fine.`}
            </span>
            <input
              ref={inputRef}
              id="order-file"
              type="file"
              accept="application/pdf,.pdf"
              className="sr-only"
              disabled={isUploading}
              onChange={(event) => choose(event.target.files?.[0])}
            />
          </label>

          {error ? (
            <Notice tone="error" className="mt-4">
              {error}
            </Notice>
          ) : null}

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button key="extract" size="lg" disabled={!file || isUploading} onClick={submit}>
              {isUploading ? (
                <LoaderCircle className="animate-spin" aria-hidden="true" />
              ) : null}
              {isUploading ? "Reading the document" : "Extract order"}
            </Button>
            {file && !isUploading ? (
              <Button
                key="clear"
                variant="ghost"
                size="lg"
                onClick={() => {
                  setFile(null);
                  setError(null);
                  setSteps([]);
                  if (inputRef.current) inputRef.current.value = "";
                }}
              >
                Remove file
              </Button>
            ) : null}
          </div>
          <ProgressSteps steps={steps} isRunning={isUploading} />
          {isUploading ? (
            <p className="mt-3 text-xs text-muted-foreground">
              Scanned pages are read twice, so this can take up to a minute. Keep this page open.
            </p>
          ) : null}
        </section>

        <aside className="rounded-xl border bg-muted/40 p-4 lg:mt-14" aria-label="What happens">
          <h2 className="text-sm font-medium">What happens to the file</h2>
          <ol className="mt-3 space-y-3">
            {STEPS.map((step, index) => (
              <li key={step} className="flex gap-3 text-sm text-muted-foreground">
                <span className="flex size-5 shrink-0 items-center justify-center rounded-full border bg-background text-xs text-foreground">
                  {index + 1}
                </span>
                {step}
              </li>
            ))}
          </ol>
          <p className="mt-4 text-xs text-muted-foreground">
            A field that is not in the document stays empty. It is never guessed.
          </p>
        </aside>
      </div>
    </PageShell>
  );
}
