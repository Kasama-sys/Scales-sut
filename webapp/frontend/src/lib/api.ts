// fetch wrapper: JSON in/out, readable FastAPI error messages, 401 -> login page.

interface FastApiError {
  detail?: string | { msg: string }[];
}

export async function api<T = unknown>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });

  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* empty body */
  }

  if (res.status === 401 && url !== "/api/login") {
    window.location.href = "/login";
    throw new Error("Login required");
  }
  if (!res.ok) {
    let msg = res.statusText;
    const detail = (data as FastApiError | null)?.detail;
    if (detail) msg = typeof detail === "string" ? detail : detail.map((d) => d.msg).join(", ");
    throw new Error(msg);
  }
  return data as T;
}
