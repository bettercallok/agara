import { act, api, face, h, toast, when } from "./lib.js";

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");
const inviteCode = location.pathname.startsWith("/i/") ? location.pathname.slice(3) : null;
const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const WAYS = { phone: "Phone", whatsapp: "WhatsApp", meet: "Google Meet" };
let me, home;

const photo = (id) => (id ? `/api/media/${id}` : null);
const personOf = (id) => home.people.find((p) => p.id === id);
const field = (label, input) => h("label", {}, label, input);
const select = (options, value) => {
  const s = h("select", {}, Object.entries(options).map(([v, text]) => h("option", { value: v }, text)));
  s.value = value;
  return s;
};

// Start-up and sign-in

async function start() {
  try { me = await api("GET", "/me"); } catch (e) {
    if (e.status === 401) return signIn(Boolean(inviteCode));
    return app.replaceChildren(h("p", {}, e.message));
  }
  if (inviteCode) return acceptInvite();
  await refresh();
}

async function signIn(isNew) {
  let from = null;
  if (inviteCode) from = await api("GET", `/invites/${inviteCode}`).catch((e) => { toast(e.message); });
  const name = h("input", { autocomplete: "name", required: true, maxLength: 80 });
  const email = h("input", { type: "email", autocomplete: "email", required: true });
  const password = h("input", { type: "password", autocomplete: isNew ? "new-password" : "current-password", required: true, minLength: isNew ? 10 : 1 });
  const submit = h("button", { class: "go" }, isNew ? "Create account" : "Sign in");
  const form = h("form", { class: "card", onsubmit: async (e) => {
    e.preventDefault();
    submit.disabled = true;
    try {
      const body = { email: email.value, password: password.value };
      await api("POST", isNew ? "/auth/signup" : "/auth/login", isNew ? { ...body, name: name.value, timezone: zone } : body);
      await start();
    } catch (err) { toast(err.message); submit.disabled = false; }
  } },
    isNew && field("Your name", name), field("Email", email),
    field(isNew ? "Password (10 characters or more)" : "Password", password), submit);
  app.replaceChildren(h("div", { class: "stack" },
    h("h1", {}, from ? `${from.from_name} wants to talk more often` : "Talk more often to the people you care about"),
    h("p", { class: "soft" }, from ? "Sign in or create an account to connect." : "Your agent finds the time. You just talk."),
    form,
    act(isNew ? "I already have an account" : "Create an account", () => signIn(!isNew), "plain")));
}

async function acceptInvite() {
  try {
    const person = await api("POST", `/invites/${inviteCode}/accept`);
    toast(`You and ${person.name} are connected.`);
  } catch (e) { toast(e.message); }
  history.replaceState(null, "", "/");
  await refresh();
}

// Home

async function refresh() {
  home = await api("GET", "/home");
  app.replaceChildren(
    h("header", { class: "row between" }, h("h1", {}, "Your people"),
      h("div", { class: "row" },
        act(home.unread ? `News (${home.unread})` : "News", news, "plain"), act("Settings", settings, "plain"))),
    section("Waiting for you", home.waiting_for_you.map(inboundCard)),
    section("How did it go?", home.did_you_talk.map(outcomeCard)),
    section("Coming up", home.upcoming.map(callCard)),
    h("h2", {}, home.people.length ? "People" : "Who would you like to talk to more?"),
    ...home.people.map(personCard),
    h("div", { class: "row add" }, act("Add someone", () => editPerson(null), home.people.length ? "" : "go")));
}

const section = (title, cards) => (cards.length ? h("section", {}, h("h2", {}, title), cards) : "");

function personCard(p) {
  const status = p.next_call ? `Next call ${when(p.next_call.starts_at)}`
    : p.last_talked_at ? `Last spoke ${new Intl.DateTimeFormat(undefined, { weekday: "long", day: "numeric", month: "short" }).format(new Date(p.last_talked_at))}`
    : p.connected ? "Connected" : "Asks go by link";
  return h("article", { class: "card" },
    h("div", { class: "row" }, face(p.name, photo(p.photo_id)),
      h("div", { class: "grow" }, h("h3", {}, p.name), h("p", { class: "soft" }, status)),
      act("More", () => personSheet(p), "plain")),
    p.nudge && h("div", { class: "note row between" }, h("p", { class: "grow words" }, p.nudge.text),
      act("Not now", async () => { await api("POST", `/nudges/${p.nudge.id}/dismiss`); await refresh(); }, "plain")),
    p.open_ask ? askStatus(p.open_ask, p) : act(`Call ${p.name} this week`, () => compose(p), "go"));
}

function askStatus(a, p) {
  const cancel = act("Withdraw", async () => { await api("POST", `/asks/${a.id}/cancel`); await refresh(); }, "plain");
  if (a.state === "waiting") {
    return h("div", { class: "row between" }, h("p", { class: "soft grow" }, `Waiting for ${p.name}`),
      a.share && act("Send the link", () => shareSheet(a, p)), cancel);
  }
  const { starts, by_person } = a.proposal;
  return h("div", { class: "stack" },
    a.reply_text && h("p", { class: "words note" }, `“${a.reply_text}”`),
    h("p", {}, !starts.length ? (a.reply_text ? "Withdraw this ask to try other times." : "None of the times worked for both of you.")
      : by_person ? `${p.name} can do:` : `Those times don't fit ${p.name}'s day. Nearby times that might:`),
    h("div", { class: "row" }, starts.map((s) => act(when(s), async () => {
      const after = await api("POST", `/asks/${a.id}/approve`, { start: s });
      await refresh();
      if (after.share) shareSheet(after, p);
    }, "go")), cancel));
}

function callCard(c) {
  const p = personOf(c.person_id);
  return h("article", { class: "card" }, h("div", { class: "row" }, face(p.name, photo(p.photo_id)),
    h("div", { class: "grow" }, h("h3", {}, p.name), h("p", { class: "soft" }, `${when(c.starts_at)}, ${WAYS[c.method]}`)),
    c.start_url && h("a", { class: "button go", href: c.start_url, target: c.method === "phone" ? "" : "_blank", rel: "noopener" }, "Call")));
}

function outcomeCard(c) {
  const p = personOf(c.person_id);
  const answer = (talked) => async () => {
    await api("POST", `/calls/${c.id}/outcome`, { talked });
    await refresh();
    if (talked) noteSheet(p, c.id);
  };
  return h("article", { class: "card" }, h("h3", {}, `Did you and ${p.name} get to talk?`),
    h("div", { class: "row" }, act("Yes", answer(true), "go"), act("Not this time", answer(false))));
}

function inboundCard(a) {
  const p = a.person_id && personOf(a.person_id);
  const words = h("input", { placeholder: "Or say it in your own words", maxLength: 1000, "aria-label": "Your answer" });
  const post = (path, body) => api("POST", `/inbox/${a.id}/${path}`, body);
  return h("article", { class: "card now" },
    h("div", { class: "row" }, face(a.from_name, p && photo(p.photo_id)),
      h("div", { class: "grow" }, h("h3", {}, `${a.from_name} would like to talk`), h("p", { class: "soft" }, `About ${a.minutes} minutes`))),
    a.message && h("p", { class: "words note" }, a.message),
    a.voice_id && h("audio", { controls: true, src: photo(a.voice_id) }),
    h("div", { class: "row" }, a.options.map((o) => act(when(o), () => accept(o), "go"))),
    h("div", { class: "row" }, h("div", { class: "grow" }, words), act("Send", async () => {
      const text = words.value.trim();
      if (!text) return words.focus();
      confirmReply(text, await post("reply", { text }));
    })),
    act("Not this week", async () => { await post("decline"); await refresh(); }, "plain"));

  async function accept(start) {
    const { booked } = await post("accept", { start });
    sheet.close();
    await refresh();
    toast(booked ? `You and ${a.from_name} are set.` : "Checking the time with their agent. We'll tell you when it's set.");
  }
  function confirmReply(text, read) {
    const done = (path, body) => async () => { await post(path, body); sheet.close(); await refresh(); };
    if (read.intent === "accept") return open(`${when(read.start)}?`, act("Yes, that time", () => accept(read.start), "go"));
    if (read.intent === "decline") return open("Say it didn't work out this time?", act(`Tell ${a.from_name}`, done("decline"), "go"));
    if (read.intent === "suggest") {
      return open("Did we get this right?", h("p", {}, "You are free:"),
        ...read.windows.map((w) => h("p", {}, `${when(w.start)} to ${when(w.end)}`)),
        act(`Tell ${a.from_name}`, done("suggest", { windows: read.windows, words: text }), "go"));
    }
    open(`Send your words to ${a.from_name}?`, h("p", { class: "words note" }, text), act("Send", done("suggest", { words: text }), "go"));
  }
}

// Sheets

function open(title, ...content) {
  sheet.replaceChildren(h("div", { class: "stack" },
    h("div", { class: "row between" }, h("h1", {}, title), h("button", { type: "button", class: "plain", onclick: () => sheet.close() }, "Close")),
    ...content));
  if (!sheet.open) sheet.showModal();
}

function compose(p) {
  const message = h("textarea", { placeholder: "Bahut din ho gaye! Thursday after dinner?", maxLength: 1000 });
  const minutes = select({ 10: "10 minutes", 20: "20 minutes", 30: "30 minutes", 45: "45 minutes", 60: "1 hour" }, 20);
  const ways = me.calendar === "on" ? WAYS : { phone: WAYS.phone, whatsapp: WAYS.whatsapp };
  const way = select(ways, p.call_method in ways ? p.call_method : "phone");
  const windows = h("div", { class: "stack" });
  const rows = [];
  const voice = recorder();
  const addWindow = (start, end) => {
    const pad = (n) => String(n).padStart(2, "0");
    const hm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    const from = start ?? new Date(Date.now() + 864e5);
    const day = h("input", { type: "date", value: `${from.getFullYear()}-${pad(from.getMonth() + 1)}-${pad(from.getDate())}` });
    const a = h("input", { type: "time", value: start ? hm(start) : "19:00" });
    const b = h("input", { type: "time", value: end ? hm(end) : "21:00" });
    const row = { read() {
      const s = new Date(`${day.value}T${a.value}`), e = new Date(`${day.value}T${b.value}`);
      if (isNaN(s) || isNaN(e)) throw new Error("Fill in the day and both times.");
      if (e <= s) e.setDate(e.getDate() + 1);
      return { start: s.toISOString(), end: e.toISOString() };
    } };
    row.el = h("div", { class: "window" }, field("Day", day), field("From", a), field("To", b),
      h("button", { type: "button", "aria-label": "Remove this time", onclick: () => { rows.splice(rows.indexOf(row), 1); row.el.remove(); hint(); } }, "×"));
    rows.push(row); windows.append(row.el); hint();
  };
  const note = h("p", { class: "soft" });
  const hint = () => { note.textContent = rows.length ? "" : "Without a time, your agent uses your call hours over the next week."; };
  hint();
  open(`Call ${p.name}`,
    field("Your words", message),
    me.ai && act("Fill in the times from my words", async () => {
      if (!message.value.trim()) return message.focus();
      const d = await api("POST", "/asks/draft", { person_id: p.id, text: message.value });
      message.value = d.message;
      [...rows].forEach((r) => r.el.remove()); rows.length = 0;
      d.windows.forEach((w) => addWindow(new Date(w.start), new Date(w.end)));
      hint();
      if (d.minutes) {
        if (![...minutes.options].some((o) => +o.value === d.minutes)) minutes.append(h("option", { value: d.minutes }, `${d.minutes} minutes`));
        minutes.value = d.minutes;
      }
    }),
    voice.el, windows, note, act("Add a time", () => addWindow()),
    h("div", { class: "pair" }, field("How long", minutes), field("How", way)),
    act(p.connected ? "Send" : "Make the link", async () => {
      const body = { person_id: p.id, minutes: +minutes.value, method: way.value, message: message.value.trim() };
      if (rows.length) body.windows = rows.map((r) => r.read());
      if (voice.blob()) body.voice_id = (await api("POST", "/media/voice", voice.blob())).id;
      const a = await api("POST", "/asks", body);
      sheet.close();
      await refresh();
      if (a.share) shareSheet(a, p);
      else if (a.state === "waiting") toast(`Sent to ${p.name}.`);
      else if (a.state === "failed") toast("That did not go through.");
    }, "go"));
}

function recorder() {
  let rec, blob = null;
  const slot = h("div", { class: "stack" });
  const reset = () => { blob = null; slot.replaceChildren(record); };
  const record = act("Record a voice note", async () => {
    if (!navigator.mediaDevices || !window.MediaRecorder) throw new Error("This browser cannot record.");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => { throw new Error("Allow the microphone to record."); });
    const chunks = [];
    rec = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      blob = new Blob(chunks, { type: rec.mimeType.split(";")[0] });
      slot.replaceChildren(h("audio", { controls: true, src: URL.createObjectURL(blob) }), act("Remove voice note", reset, "plain"));
    };
    rec.start();
    setTimeout(() => rec.state === "recording" && rec.stop(), 120000);
    slot.replaceChildren(act("Stop recording", () => rec.stop(), "danger"));
  });
  reset();
  sheet.addEventListener("close", () => rec?.state === "recording" && rec.stop(), { once: true });
  return { el: slot, blob: () => blob };
}

function shareSheet(a, p) {
  open(`Send this to ${p.name}`, h("p", { class: "words note" }, a.share.text),
    h("p", { class: "soft" }, `It goes from your own WhatsApp. ${p.name} taps a time, with nothing to install.`),
    h("a", { class: "button go", href: a.share.whatsapp_url, target: "_blank", rel: "noopener" }, "Open WhatsApp"),
    act("Copy the message", async () => { await navigator.clipboard.writeText(a.share.text); toast("Copied."); }));
}

async function noteSheet(p, callId) {
  const text = h("textarea", { placeholder: "Riya's interview is on Friday", maxLength: 2000 });
  const day = h("input", { type: "date" });
  open("Anything to remember?", h("p", { class: "soft" }, `Only you can see this. ${me.ai ? "If there is a date in it, your agent brings it back that day." : "Pick a day to be reminded."}`),
    field("Note", text), field(me.ai ? "Remind me on (optional)" : "Remind me on", day),
    act("Save", async () => {
      if (!text.value.trim()) return text.focus();
      const n = await api("POST", `/people/${p.id}/notes`, { text: text.value, call_id: callId ?? null, remind_on: day.value || null });
      sheet.close();
      toast(n.nudge ? `Saved. We'll remind you ${when(n.nudge.due_at)}.` : "Saved.");
      await refresh();
    }, "go"));
}

async function personSheet(p) {
  const notes = await api("GET", `/people/${p.id}/notes`);
  open(p.name,
    h("div", { class: "row" }, act("Edit", () => editPerson(p)), act("Add a note", () => noteSheet(p)),
      !p.connected && act("Invite to the app", async () => {
        const { url } = await api("POST", `/people/${p.id}/invite`);
        open(`Invite ${p.name}`, h("p", { class: "words note" }, url), h("p", { class: "soft" }, "Works once, for 7 days."),
          act("Copy the link", async () => { await navigator.clipboard.writeText(url); toast("Copied."); }, "go"));
      })),
    p.nudges_paused && h("div", { class: "note row between" }, h("p", { class: "grow" }, "Reminders about them are paused."),
      act("Turn on", async () => { await api("PATCH", `/people/${p.id}`, { nudges_paused: false }); sheet.close(); await refresh(); })),
    p.connected && h("label", { class: "check" }, h("input", { type: "checkbox", checked: p.muted, onchange: async (e) => {
      try { await api("PATCH", `/people/${p.id}`, { muted: e.target.checked }); await refresh(); } catch (err) { toast(err.message); }
    } }), "Mute their asks. They are not told."),
    h("h2", {}, "Your notes"),
    notes.length ? "" : h("p", { class: "soft" }, "Nothing yet."),
    ...notes.map((n) => h("div", { class: "note row between" },
      h("div", { class: "grow" }, h("p", { class: "words" }, n.text), h("p", { class: "soft" }, new Date(n.created_at).toLocaleDateString())),
      act("Delete", async () => { await api("DELETE", `/notes/${n.id}`); await refresh(); personSheet(p); }, "plain danger"))),
    p.connected && act("Disconnect", async () => {
      if (!window.confirm(`${p.name}'s agent will no longer be able to send you asks. Continue?`)) return;
      await api("DELETE", `/people/${p.id}/connection`); sheet.close(); await refresh();
    }, "plain danger"),
    act(`Remove ${p.name}`, async () => {
      if (!window.confirm(`Remove ${p.name} and your notes about them? This cannot be undone.`)) return;
      await api("DELETE", `/people/${p.id}`); sheet.close(); await refresh();
    }, "plain danger"));
}

const photoField = () => h("input", { type: "file", accept: "image/jpeg,image/png,image/webp" });
const upload = async (input) => (input.files[0] ? { photo_id: (await api("POST", "/media/photo", input.files[0])).id } : {});
const zones = (value) => select(Object.fromEntries([...new Set([value, ...Intl.supportedValuesOf("timeZone")])].map((z) => [z, z.replaceAll("_", " ")])), value);

function editPerson(p) {
  const name = h("input", { value: p?.name ?? "", maxLength: 80, placeholder: "Maa" });
  const phone = h("input", { type: "tel", value: p?.phone ?? "", placeholder: "+91 98765 43210" });
  const tz = zones(p?.timezone ?? "Asia/Kolkata");
  const language = select({ en: "English", hi: "हिन्दी", hinglish: "Hinglish" }, p?.language ?? "en");
  const way = select(WAYS, p?.call_method ?? "phone");
  const pic = photoField();
  open(p ? `Edit ${p.name}` : "Add someone", field("What you call them", name), field("Phone, with country code", phone),
    h("div", { class: "pair" }, field("Their language", language), field("Usual way to call", way)),
    field("Their time zone", tz), field("Photo", pic),
    act("Save", async () => {
      if (!name.value.trim()) return name.focus();
      const body = { name: name.value, phone: phone.value || null, timezone: tz.value, language: language.value, call_method: way.value, ...(await upload(pic)) };
      await api(p ? "PATCH" : "POST", p ? `/people/${p.id}` : "/people", body);
      sheet.close(); await refresh();
    }, "go"));
}

function settings() {
  const name = h("input", { value: me.name, maxLength: 80 });
  const tz = zones(me.timezone);
  const pic = photoField();
  const clock = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const minutes = (v) => { const [a, b] = v.split(":").map(Number); return a * 60 + b; };
  const hours = DAYS.map((label, weekday) => {
    const own = me.call_hours.filter((x) => x.weekday === weekday);
    const set = me.call_hours.length ? own[0] : { start_minute: 540, end_minute: 1260 };
    const on = h("input", { type: "checkbox", checked: Boolean(set) });
    const a = h("input", { type: "time", value: clock(set?.start_minute ?? 1200), "aria-label": `${label} from` });
    const b = h("input", { type: "time", value: clock((set?.end_minute ?? 1320) % 1440), "aria-label": `${label} to` });
    return { el: h("div", { class: "pair hours" }, h("label", { class: "check" }, on, label), h("div", { class: "pair" }, a, b)),
      read: () => (on.checked ? [{ weekday, start_minute: minutes(a.value), end_minute: minutes(b.value) || 1440 }] : []) };
  });
  const contacts = h("input", { type: "checkbox", checked: me.visibility === "contacts" });
  const calendar = {
    unavailable: () => h("p", { class: "soft" }, "Google Calendar is not set up on this server. Call hours work on their own."),
    off: () => act("Connect Google Calendar", connect), needs_reconnect: () => act("Reconnect Google Calendar", connect, "go"),
    on: () => act("Disconnect Google Calendar", async () => { await api("DELETE", "/calendar"); me = await api("GET", "/me"); settings(); }),
  }[me.calendar];
  async function connect() { location.href = (await api("POST", "/calendar/connect")).url; }
  open("Settings", field("Your name", name), field("Your photo, shown with your asks", pic), field("Your time zone", tz),
    h("h2", {}, "When you like to talk"), ...hours.map((x) => x.el),
    h("h2", {}, "Calendar"), h("p", { class: "soft" }, "We see when you are busy, never what your events are."), calendar(),
    h("h2", {}, "Privacy"), h("label", { class: "check" }, contacts, `People you approved can find you as ${me.handle}`),
    act("Save", async () => {
      const chosen = hours.flatMap((x) => x.read());
      if (!chosen.length) throw new Error("Pick at least one day.");
      const extra = await upload(pic);
      await api("PUT", "/me/call-hours", chosen);
      me = await api("PATCH", "/me", { name: name.value, timezone: tz.value, visibility: contacts.checked ? "contacts" : "private", ...extra });
      sheet.close(); toast("Saved.");
    }, "go"),
    act("Sign out", async () => { await api("POST", "/auth/logout"); sheet.close(); location.href = "/"; }, "plain"));
}

async function news() {
  const list = await api("GET", "/notifications");
  open("News", list.length ? "" : h("p", { class: "soft" }, "Nothing new."),
    ...list.map((n) => h("div", { class: n.read_at ? "" : "note" }, h("p", { class: "words" }, n.text), h("p", { class: "soft" }, when(n.created_at)))));
  await api("POST", "/notifications/read");
  await refresh();
}

setInterval(() => {
  const typing = ["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName);
  if (me && home && !document.hidden && !sheet.open && !typing) refresh().catch(() => {});
}, 20000);

start();
