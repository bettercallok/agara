// Shared helpers. Text always goes in as text, never as HTML.

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k in el && k !== "list") el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...children.flat().filter((c) => c != null && c !== false));
  return el;
}

export async function api(method, path, body) {
  const raw = body instanceof Blob;
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? {} : { "Content-Type": raw ? body.type : "application/json" },
    body: raw ? body : body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => { throw new Error("You seem to be offline. Try again in a moment."); });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    const text = Array.isArray(d) ? d.map((e) => e.msg.replace(/^Value error, /, "")).join(". ") : d;
    throw Object.assign(new Error(text || "Something went wrong. Try again."), { status: res.status });
  }
  return data;
}

let timer;
export function toast(text) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.classList.add("on");
  clearTimeout(timer);
  timer = setTimeout(() => el.classList.remove("on"), 4000);
}

/** A button that cannot be pressed twice while it works, and shows what went wrong. */
export function act(label, fn, cls = "") {
  const b = h("button", { type: "button", class: cls }, label);
  b.addEventListener("click", async () => {
    b.disabled = true;
    try { await fn(); } catch (e) { toast(e.message); } finally { b.disabled = false; }
  });
  return b;
}

export function face(name, src) {
  return src ? h("img", { class: "face", src, alt: "" }) : h("div", { class: "face", "aria-hidden": "true" }, [...name][0].toUpperCase());
}

export const when = (iso, locale) => new Intl.DateTimeFormat(locale, {
  weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
}).format(new Date(iso));
