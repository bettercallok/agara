/**
 * Keeps a recording on the phone until it has truly been sent.
 *
 * Every item is saved before the first try, so closing the page or losing signal never loses
 * someone's voice. The backend recognises `clientId`, so sending twice is safe.
 */

import { HttpError, request } from "./http";

export interface Outgoing {
  clientId: string;
  path: string;
  fields: Record<string, string>;
  file?: Blob;
  createdAt: number;
}

export type NewOutgoing = Omit<Outgoing, "clientId" | "createdAt">;

export interface Delivered<T> {
  item: Outgoing;
  answer: T;
}

const DATABASE = "ai-atlas-voice";
const STORE = "outbox";

/** Sends now. Resolves to "kept" when there is no connection, and `flush` will try again. */
export async function sendOrKeep<T>(item: NewOutgoing): Promise<T | "kept"> {
  const outgoing = { ...item, clientId: crypto.randomUUID(), createdAt: Date.now() };
  // Private browsing can block storage. Sending still works, only without the safety net.
  await withStore("readwrite", (store) => store.put(outgoing)).catch(() => undefined);
  return deliver<T>(outgoing);
}

/** Tries everything still waiting for this path, oldest first. */
export async function flush<T>(path: string): Promise<Delivered<T>[]> {
  const delivered: Delivered<T>[] = [];
  for (const item of await waiting(path)) {
    try {
      const answer = await deliver<T>(item);
      if (answer === "kept") break;
      delivered.push({ item, answer });
    } catch (error) {
      // Refused for good, so `deliver` has let it go. The next one may still be fine.
      if (!(error instanceof HttpError)) throw error;
    }
  }
  return delivered;
}

export async function waiting(path: string): Promise<Outgoing[]> {
  const all = await withStore<Outgoing[]>("readonly", (store) => store.getAll()).catch(() => []);
  return all.filter((item) => item.path === path).sort((a, b) => a.createdAt - b.createdAt);
}

async function deliver<T>(item: Outgoing): Promise<T | "kept"> {
  const body = new FormData();
  body.set("client_id", item.clientId);
  for (const [name, value] of Object.entries(item.fields)) body.set(name, value);
  if (item.file) body.set("file", item.file, "upload");

  try {
    const answer = await request<T>(item.path, { method: "POST", body });
    await forget(item);
    return answer;
  } catch (error) {
    if (error instanceof HttpError && !error.isTemporary) {
      await forget(item);
      throw error;
    }
    return "kept";
  }
}

async function forget(item: Outgoing): Promise<void> {
  await withStore("readwrite", (store) => store.delete(item.clientId)).catch(() => undefined);
}

async function withStore<T>(
  mode: IDBTransactionMode,
  work: (store: IDBObjectStore) => IDBRequest,
): Promise<T> {
  const database = await openDatabase();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = database.transaction(STORE, mode);
      const result = work(transaction.objectStore(STORE));
      transaction.oncomplete = () => resolve(result.result as T);
      transaction.onerror = transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open(DATABASE, 1);
    opening.onupgradeneeded = () =>
      opening.result.createObjectStore(STORE, { keyPath: "clientId" });
    opening.onsuccess = () => resolve(opening.result);
    opening.onerror = () => reject(opening.error);
  });
}
