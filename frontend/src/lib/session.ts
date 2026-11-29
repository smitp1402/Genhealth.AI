/**
 * The signed-in session, kept in the browser's local storage.
 *
 * Components read it with `useSession()`, which re-renders them when it changes,
 * also when the user signs in or out in another tab.
 */
import { useSyncExternalStore } from "react";

const STORAGE_KEY = "order-intake.session";
const CHANGE_EVENT = "order-intake:session";

export interface Session {
  token: string;
  email: string;
}

function parse(raw: string | null): Session | null {
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (
      typeof value === "object" &&
      value !== null &&
      "token" in value &&
      "email" in value &&
      typeof value.token === "string" &&
      typeof value.email === "string"
    ) {
      return { token: value.token, email: value.email };
    }
  } catch {
    // Unreadable data is treated as "not signed in".
  }
  return null;
}

function readRaw(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function getSession(): Session | null {
  return typeof window === "undefined" ? null : parse(readRaw());
}

export function saveSession(session: Session): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function clearSession(): void {
  window.localStorage.removeItem(STORAGE_KEY);
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

export type SessionState =
  | { status: "loading" }
  | { status: "signed-out" }
  | { status: "signed-in"; session: Session };

const SERVER_SNAPSHOT = "\u0000server";

/** "loading" on the server and during the first paint, then the real state. */
export function useSession(): SessionState {
  const raw = useSyncExternalStore(
    subscribe,
    () => readRaw() ?? "",
    () => SERVER_SNAPSHOT,
  );
  if (raw === SERVER_SNAPSHOT) return { status: "loading" };
  const session = parse(raw);
  return session ? { status: "signed-in", session } : { status: "signed-out" };
}
