"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

interface DeleteButtonProps {
  onConfirm: () => void;
  disabled?: boolean;
  /** Names the order for screen readers, for example "order for Ada Lovelace". */
  label: string;
}

/** A delete control that asks once more before it acts. */
export function DeleteButton({ onConfirm, disabled, label }: DeleteButtonProps) {
  const [isAsking, setIsAsking] = useState(false);

  if (!isAsking) {
    return (
      <Button
        key="ask"
        variant="ghost"
        size="icon"
        disabled={disabled}
        aria-label={`Delete ${label}`}
        onClick={() => setIsAsking(true)}
      >
        <Trash2 aria-hidden="true" />
      </Button>
    );
  }
  return (
    <span className="flex items-center gap-1">
      <Button
        key="confirm"
        variant="destructive"
        size="sm"
        disabled={disabled}
        onClick={() => {
          setIsAsking(false);
          onConfirm();
        }}
      >
        Delete
      </Button>
      <Button key="cancel" variant="ghost" size="sm" onClick={() => setIsAsking(false)}>
        Cancel
      </Button>
    </span>
  );
}
