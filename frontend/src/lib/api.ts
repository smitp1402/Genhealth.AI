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

export function signIn(email: string, password: string): Promise<Session> {
  return authenticate("/api/auth/login", email, password);
}

export function signUp(email: string, password: string): Promise<Session> {
  return authenticate("/api/auth/register", email, password);
}
