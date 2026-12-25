/** Every interface word for the voice screens, in English. Other languages match this shape. */
export const en = {
  locale: "en-IN",
  languageNames: {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
  } as Record<string, string>,

  letter: {
    from: "From",
    to: "To",
  },

  player: {
    play: "Play",
    pause: "Pause",
    failed: "It didn't play. Tap to try again.",
  },

  thought: {
    listenTo: (name: string) => `Listen to ${name}`,
    photoFrom: (name: string) => `A photo from ${name}`,
    inLanguage: (language: string) => `In ${language}`,
    findingWords: "Writing down the words…",
    readAloud: "Read it to me",
    computerVoice: (name: string) => `A computer voice reads this, not ${name}.`,
    exactWords: (name: string) => `${name}'s exact words`,
  },

  recorder: {
    start: "Start recording",
    stop: "Stop recording",
    asking: "Allow the microphone to begin",
    blocked: "The microphone is off for this page. Turn it on in your browser settings, or write instead.",
    unsupported: "This browser can't record. You can write instead.",
    listening: "Listening…",
    again: "Record again",
    yours: "Your recording",
  },

  compose: {
    title: (name: string) => `A thought for ${name}`,
    missedTitle: (name: string) => `${name} didn't pick up? Leave a few words.`,
    couldSay: "You could say:",
    missedLine: (freeUntil?: string) =>
      `I just tried to call you. ${freeUntil ? `I'm free till ${freeUntil}. ` : ""}Call me when you can.`,
    kinds: { voice: "Voice", photo: "Photo", text: "Write" },
    choosePhoto: "Choose a photo",
    changePhoto: "Choose another photo",
    chosenPhoto: "The photo you chose",
    caption: "Add a line, if you like",
    line: (name: string) => `What would you like to tell ${name}?`,
    prepare: (name: string) => `Get it ready for ${name}`,
    preparing: "Getting it ready…",
    failed: "That didn't work. Please try again.",
    keptTitle: "Saved on this phone",
    keptBody: "There's no internet right now. We'll get it ready when you're back online.",
    privacy: (language: string) =>
      `Sarvam AI writes down your words and carries them into ${language}. Anyone with the link can open this one thought for 7 days.`,
  },

  sent: {
    title: (name: string) => `Ready for ${name}`,
    body: (name: string) => `Open WhatsApp, pick ${name}, and press send.`,
    letCall: (name: string) => `Let ${name} call me from this letter`,
    letCallNote: (phone: string) => `Anyone with the link can see your number, ${phone}.`,
    bodyInChat: (name: string) => `WhatsApp opens on your chat with ${name}. Press send.`,
    whatsapp: "Send on WhatsApp",
    copy: "Copy the link",
    copied: "Link copied",
    preview: (name: string) => `What ${name} will see`,
    you: "you",
    noWords: (name: string) =>
      `We couldn't finish the written words. ${name} can still open what you sent.`,
    noReplyWords: (name: string) =>
      `We couldn't finish the written words. What ${name} sent is safe.`,
    tryAgain: "Try the words again",
    fix: "Fix the words",
    fixLabel: "What you said",
    save: "Save",
    cancelLink: "Cancel this link",
    cancelled: "This link no longer works.",
    another: "Send another thought",
    replies: (name: string) => `From ${name}`,
  },

  guest: {
    loading: "Opening your letter…",
    offlineTitle: "No connection",
    offlineBody: "Check your internet and try again.",
    tryAgain: "Try again",
    closedTitle: "This letter can't be opened",
    closedBody: "The link has expired or was cancelled. Ask for a new one.",
    call: (name: string) => `Call ${name}`,
    callNote: "Your phone will open. Press its call button.",
    replyTitle: (name: string) => `Answer ${name}`,
    replyByVoice: "Reply by voice",
    writeBack: "Write back",
    writeLabel: "Your answer",
    send: "Send",
    sending: "Sending…",
    cancel: "Go back",
    sentTitle: (name: string) => `Sent to ${name}`,
    sentBody: "You can close this page now.",
    keptTitle: "Saved on this phone",
    keptBody: "There's no internet right now. Keep this page open, and it will be sent when you're back online.",
    replyAgain: "Send another reply",
    failed: "That didn't send. Please try again.",
    privacy: (name: string) =>
      `Only ${name} gets your answer. Sarvam AI turns your voice into words so ${name} can read it.`,
  },
};

export type Words = typeof en;
