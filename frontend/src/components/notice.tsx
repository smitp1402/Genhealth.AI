import { CircleAlert, CircleCheck } from "lucide-react";

import { cn } from "@/lib/utils";

interface NoticeProps {
  tone: "error" | "success";
  children: React.ReactNode;
  className?: string;
}

/** A short inline message. Errors are announced to screen readers at once. */
export function Notice({ tone, children, className }: NoticeProps) {
  const isError = tone === "error";
  const Icon = isError ? CircleAlert : CircleCheck;
  return (
    <div
      role={isError ? "alert" : "status"}
      className={cn(
        "flex items-start gap-2 rounded-lg border px-3 py-2 text-sm",
        isError
          ? "border-destructive/40 bg-destructive/10 text-destructive"
          : "border-success/40 bg-success/10 text-success",
        className,
      )}
    >
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 break-words">{children}</div>
    </div>
  );
}
