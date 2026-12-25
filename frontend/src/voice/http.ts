/** Small fetch wrapper for the voice half. The shared api client can replace it later. */

export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }

  /** True when the same request could work later, such as during a restart. */
  get isTemporary(): boolean {
    return this.status >= 500;
  }
}

type HeaderSource = () => Record<string, string> | Promise<Record<string, string>>;
let signedInHeaders: HeaderSource = () => ({});

/** The shared app calls this once with its login header. Guests never have one. */
export function setSignedInHeaders(source: HeaderSource): void {
  signedInHeaders = source;
}

/** The login header, for the other api client. */
export const signedIn = async () => signedInHeaders();

let onSignedOut: () => void = () => {};

/** Called when the backend no longer accepts this login. */
export function whenSignedOut(told: () => void): void {
  onSignedOut = told;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = { ...(await signedInHeaders()), ...(init.headers as Record<string, string>) };
  const response = await fetch(path, { ...init, headers });
  if (response.status === 401) onSignedOut();
  if (!response.ok) throw new HttpError(response.status, await readDetail(response));
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** The backend writes `detail` for people. Anything else is for developers, so it is dropped. */
async function readDetail(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
  return typeof detail === "string" ? detail : "";
}
