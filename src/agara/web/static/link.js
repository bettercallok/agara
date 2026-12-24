import { act, api, face, h, toast, when } from "./lib.js";

const T = {
  en: {
    title: (n) => `${n} would like to talk`, minutes: (m) => `About ${m} minutes. Pick a time:`,
    own: "Or say it in your own words", hint: "Sunday 11 is better", read: "Send", no: "Not this week",
    booked: (n) => `You and ${n} are set`, phone: (n) => `${n} will call you.`, whatsapp: (n) => `${n} will call you on WhatsApp.`,
    meet: "Open Google Meet", taken: "That time was just taken. Here are others.",
    yes: (t) => `Yes, ${t}`, back: "Go back", sure: "Did we get this right?",
    tell: (n) => `Tell ${n}`, free: "You are free:", unclear: (n) => `Shall we send your words to ${n}?`,
    declineQ: "Shall we say it didn't work out this time?", sent: (n) => `${n} will see your answer. You can close this page.`,
    closed: "This ask is closed.", thanks: "Thank you.",
  },
  hi: {
    title: (n) => `${n} आपसे बात करना चाहते हैं`, minutes: (m) => `लगभग ${m} मिनट। समय चुनें:`,
    own: "या अपने शब्दों में लिखें", hint: "रविवार 11 बजे ठीक रहेगा", read: "भेजें", no: "इस हफ़्ते नहीं",
    booked: (n) => `आपकी और ${n} की बात तय है`, phone: (n) => `${n} आपको फ़ोन करेंगे।`, whatsapp: (n) => `${n} आपको WhatsApp पर कॉल करेंगे।`,
    meet: "Google Meet खोलें", taken: "वह समय अभी भर गया। ये समय खाली हैं।",
    yes: (t) => `हाँ, ${t}`, back: "वापस", sure: "क्या यह सही है?",
    tell: (n) => `${n} को बताएँ`, free: "आप इस समय खाली हैं:", unclear: (n) => `क्या आपके शब्द ${n} को भेज दें?`,
    declineQ: "क्या बता दें कि इस बार नहीं हो पाएगा?", sent: (n) => `${n} आपका जवाब देख लेंगे। आप यह पेज बंद कर सकते हैं।`,
    closed: "यह अनुरोध बंद हो चुका है।", thanks: "धन्यवाद।",
  },
  hinglish: {
    title: (n) => `${n} aapse baat karna chahte hain`, minutes: (m) => `Lagbhag ${m} minute. Time chuniye:`,
    own: "Ya apne shabdon mein likhiye", hint: "Sunday 11 baje theek rahega", read: "Bhejiye", no: "Is hafte nahi",
    booked: (n) => `Aapki aur ${n} ki baat tay hai`, phone: (n) => `${n} aapko phone karenge.`, whatsapp: (n) => `${n} aapko WhatsApp par call karenge.`,
    meet: "Google Meet kholiye", taken: "Woh time abhi bhar gaya. Yeh time khaali hain.",
    yes: (t) => `Haan, ${t}`, back: "Wapas", sure: "Kya yeh sahi hai?",
    tell: (n) => `${n} ko bataiye`, free: "Aap is time khaali hain:", unclear: (n) => `Kya aapke shabd ${n} ko bhej dein?`,
    declineQ: "Kya bata dein ki is baar nahi ho payega?", sent: (n) => `${n} aapka jawab dekh lenge. Aap yeh page band kar sakte hain.`,
    closed: "Yeh request band ho chuki hai.", thanks: "Dhanyavaad.",
  },
};

const app = document.getElementById("app");
const token = location.pathname.split("/").pop();
const base = `/r/${token}`;
let view, t, locale;

async function load() {
  try {
    view = await api("GET", base);
  } catch (e) {
    return app.replaceChildren(h("div", { class: "stack" }, h("h1", {}, e.message)));
  }
  t = T[view.language] ?? T.en;
  locale = view.language === "hi" ? "hi-IN" : "en-IN";
  document.documentElement.lang = view.language === "hi" ? "hi" : "en";
  const n = view.from_name;
  if (view.state === "open") return show(t.title(n), ...ask());
  if (view.state === "booked") return show(t.booked(n), ...booked());
  show(view.state === "sent" ? t.thanks : t.closed, view.state === "sent" && h("p", {}, t.sent(n)));
}

function show(title, ...rest) {
  app.replaceChildren(h("div", { class: "stack" },
    face(view.from_name, view.has_photo ? `/api${base}/photo` : null), h("h1", {}, title), ...rest));
}

function ask() {
  const words = h("textarea", { placeholder: t.hint, maxLength: 1000 });
  return [
    view.message && h("p", { class: "words note" }, view.message),
    view.has_voice && h("audio", { controls: true, src: `/api${base}/voice` }),
    h("p", { class: "soft" }, t.minutes(view.minutes)),
    h("div", { class: "stack options" }, view.options.map((o) => act(when(o, locale), () => accept(o), "go"))),
    h("label", {}, t.own, words),
    act(t.read, async () => {
      const text = words.value.trim();
      if (!text) return words.focus();
      confirm(text, view.can_type ? await api("POST", `${base}/reply`, { text }) : { intent: "unclear" });
    }),
    act(t.no, () => confirm("", { intent: "decline" }), "plain"),
  ];
}

// Whatever we understood, the person says yes to it before anything happens.
function confirm(words, read) {
  const n = view.from_name;
  const back = act(t.back, load, "plain");
  const send = (path, body) => async () => { await api("POST", `${base}/${path}`, body); await load(); };
  if (read.intent === "accept") return show(t.sure, act(t.yes(when(read.start, locale)), () => accept(read.start), "go"), back);
  if (read.intent === "decline") return show(t.declineQ, act(t.tell(n), send("decline"), "go"), back);
  if (read.intent === "suggest") {
    const time = new Intl.DateTimeFormat(locale, { hour: "numeric", minute: "2-digit" });
    const lines = read.windows.map((w) => h("p", {}, `${when(w.start, locale)} – ${time.format(new Date(w.end))}`));
    return show(t.sure, h("p", { class: "soft" }, t.free), ...lines, act(t.tell(n), send("suggest", { windows: read.windows, words }), "go"), back);
  }
  show(t.unclear(n), h("p", { class: "words note" }, words), act(t.tell(n), send("suggest", { words }), "go"), back);
}

async function accept(start) {
  try {
    const { booked } = await api("POST", `${base}/accept`, { start });
    if (!booked) toast(t.taken);
  } finally { await load(); }
}

function booked() {
  return [
    h("p", { class: "words" }, when(view.start, locale)),
    view.method === "meet" ? h("a", { class: "button go", href: view.join_url }, t.meet) : h("p", {}, t[view.method](view.from_name)),
  ];
}

load();
