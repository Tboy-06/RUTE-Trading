// Talks to RUTE's Python API. Same rules as the old auth.js:
// every call carries X-RUTE (other websites cannot add it), a lapsed session goes to the
// login page, and "Failed to fetch" becomes a sentence a person can act on.

export class ApiError extends Error {
  status: number;
  detail: unknown;
  offline: boolean;
  constructor(message: string, status = 0, detail: unknown = null, offline = false) {
    super(message);
    this.status = status;
    this.detail = detail;
    this.offline = offline;
  }
}

type Options = { method?: string; body?: unknown };

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function api<T = any>(path: string, opts: Options = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method: opts.method || 'GET',
      credentials: 'same-origin',
      headers: { 'X-RUTE': '1', ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError("Can't reach RUTE. Check it is still running on the laptop", 0, null, true);
  }
  if (res.status === 401 && !path.startsWith('/api/auth/') && !location.pathname.endsWith('/login.html')) {
    location.href = '/login.html';
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : (detail as { message?: string } | null)?.message || `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, detail);
  }
  return data as T;
}

export const post = <T = unknown>(path: string, body: unknown = {}) => api<T>(path, { method: 'POST', body });
export const del = <T = unknown>(path: string) => api<T>(path, { method: 'DELETE' });

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
