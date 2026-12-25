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

  guest: {
    loading: "Opening your letter…",
    offlineTitle: "No connection",
    offlineBody: "Check your internet and try again.",
    tryAgain: "Try again",
    closedTitle: "This letter can't be opened",
    closedBody: "The link has expired or was cancelled. Ask for a new one.",
    listenTo: (name: string) => `Listen to ${name}`,
    photoFrom: (name: string) => `A photo from ${name}`,
    inLanguage: (language: string) => `In ${language}`,
    findingWords: "Writing down the words…",
    readAloud: "Read it to me",
    computerVoice: (name: string) => `A computer voice reads this, not ${name}.`,
    exactWords: (name: string) => `${name}'s exact words`,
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
