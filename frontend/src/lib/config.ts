const DEFAULT_API_URL = "http://localhost:8020";

/** Public URL of the API, as seen by the browser. Read at build time. */
export const API_URL: string = (
  process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL
).replace(/\/+$/, "");

export const API_DOCS_URL = `${API_URL}/docs`;
