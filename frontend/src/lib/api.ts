import { API_URL } from "@/lib/config";
import { type Session, clearSession, getSession } from "@/lib/session";
import type { ApiEnvelope, Order, OrderValues, PageMeta } from "@/lib/types";

export const MAX_UPLOAD_MB = 10;
const UPLOAD_TIMEOUT_MS = 180_000;
const REQUEST_TIMEOUT_MS = 20_000;

/** An error with a message that is safe to show to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

function isEnvelope(body: unknown): body is ApiEnvelope<unknown> {
  return typeof body === "object" && body !== null && "success" in body;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs: number = REQUEST_TIMEOUT_MS,
): Promise<{ data: T; meta: PageMeta | null }> {
  const session = getSession();
  const headers = new Headers(init.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers,
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (error: unknown) {
    const timedOut = error instanceof DOMException && error.name === "TimeoutError";
    throw new ApiError(
      timedOut
        ? "The server took too long to answer. Try again."
        : "Cannot reach the server. Check your connection and try again.",
    );
  }

  const body: unknown = await response.json().catch(() => null);
  if (!isEnvelope(body)) {
    throw new ApiError(`The server sent an unexpected reply (${response.status}).`, response.status);
  }
  if (response.status === 401 && session) {
    // The token expired or is no longer valid: sign out, and the page sends the user to sign in.
    clearSession();
    throw new ApiError("Your session has ended. Sign in again.", 401);
  }
  if (!response.ok || !body.success || body.data === null) {
    throw new ApiError(body.error ?? `Request failed (${response.status}).`, response.status);
  }
  return { data: body.data as T, meta: body.meta };
}

function json(method: string, payload: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  };
}

export async function listOrders(
  page: number,
  limit: number,
): Promise<{ orders: Order[]; meta: PageMeta }> {
  const { data, meta } = await request<Order[]>(`/api/orders?page=${page}&limit=${limit}`);
  return { orders: data, meta: meta ?? { total: data.length, page, limit } };
}

export async function getOrder(id: string): Promise<Order> {
  return (await request<Order>(`/api/orders/${encodeURIComponent(id)}`)).data;
}

export async function createOrder(values: OrderValues): Promise<Order> {
  return (await request<Order>("/api/orders", json("POST", values))).data;
}

export async function updateOrder(id: string, changes: Partial<OrderValues>): Promise<Order> {
  const path = `/api/orders/${encodeURIComponent(id)}`;
  return (await request<Order>(path, json("PATCH", changes))).data;
}

export async function confirmOrder(id: string): Promise<Order> {
  const path = `/api/orders/${encodeURIComponent(id)}/confirm`;
  return (await request<Order>(path, { method: "POST" })).data;
}

export async function deleteOrder(id: string): Promise<void> {
  await request<{ id: string }>(`/api/orders/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export async function uploadOrder(file: File): Promise<Order> {
  const form = new FormData();
  form.append("file", file);
  const init: RequestInit = { method: "POST", body: form };
  return (await request<Order>("/api/orders/upload", init, UPLOAD_TIMEOUT_MS)).data;
}

type StreamEvent =
  | { type: "step"; message: string }
  | { type: "done"; order: Order }
  | { type: "error"; status: number; message: string };

function isStreamEvent(value: unknown): value is StreamEvent {
  return typeof value === "object" && value !== null && "type" in value;
}

/**
 * Upload a PDF and receive each processing step while it happens.
 * `onStep` is called with a short message per step; the promise resolves with the saved order.
 */
export async function uploadOrderWithSteps(
  file: File,
  onStep: (message: string) => void,
): Promise<Order> {
  const session = getSession();
  const form = new FormData();
  form.append("file", file);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/orders/upload/stream`, {
      method: "POST",
      body: form,
      headers: session ? { Authorization: `Bearer ${session.token}` } : undefined,
      signal: AbortSignal.timeout(UPLOAD_TIMEOUT_MS),
    });
  } catch {
    throw new ApiError("Cannot reach the server. Check your connection and try again.");
  }
  if (!response.ok || !response.body) {
    const body: unknown = await response.json().catch(() => null);
    if (response.status === 401 && session) clearSession();
    const message = isEnvelope(body) ? body.error : null;
    throw new ApiError(message ?? `Upload failed (${response.status}).`, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffered = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffered += decoder.decode(value, { stream: !done });
      const lines = buffered.split("\n");
      buffered = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const event: unknown = JSON.parse(line);
        if (!isStreamEvent(event)) continue;
        if (event.type === "step") onStep(event.message);
        if (event.type === "error") throw new ApiError(event.message, event.status);
        if (event.type === "done") return event.order;
      }
      if (done) break;
    }
  } catch (error: unknown) {
    if (error instanceof ApiError) throw error;
    throw new ApiError("The connection was lost while the document was being read. Try again.");
  }
  throw new ApiError("The server stopped before the document was finished. Try again.");
}

/** Client-side check before upload. Returns a message, or null when the file is acceptable. */
export function checkUploadFile(file: File): string | null {
  const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
  if (!isPdf) return "Choose a PDF file.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return `The file is larger than ${MAX_UPLOAD_MB} MB.`;
  return null;
}

interface AuthReply {
  access_token: string;
  user: { id: string; email: string };
}

async function authenticate(path: string, email: string, password: string): Promise<Session> {
  const { data } = await request<AuthReply>(path, json("POST", { email, password }));
  return { token: data.access_token, email: data.user.email };
}

/** Start a demo session: a new, separate user with an empty order list, no sign-up needed. */
export async function startDemo(): Promise<Session> {
  const { data } = await request<AuthReply>("/api/auth/demo", { method: "POST" });
  return { token: data.access_token, email: data.user.email };
}

export function signIn(email: string, password: string): Promise<Session> {
  return authenticate("/api/auth/login", email, password);
}

export function signUp(email: string, password: string): Promise<Session> {
  return authenticate("/api/auth/register", email, password);
}
