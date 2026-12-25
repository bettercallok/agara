import type { Words } from "./en";

export const hi: Words = {
  locale: "hi-IN",
  languageNames: {
    "en-IN": "अंग्रेज़ी",
    "hi-IN": "हिन्दी",
    "bn-IN": "बांग्ला",
    "gu-IN": "गुजराती",
    "kn-IN": "कन्नड़",
    "ml-IN": "मलयालम",
    "mr-IN": "मराठी",
    "od-IN": "ओड़िया",
    "pa-IN": "पंजाबी",
    "ta-IN": "तमिल",
    "te-IN": "तेलुगु",
  },

  letter: {
    from: "प्रेषक",
    to: "सेवा में",
  },

  player: {
    play: "चलाएँ",
    pause: "रोकें",
    failed: "आवाज़ नहीं चली। फिर से छुएँ।",
  },

  recorder: {
    start: "बोलना शुरू करें",
    stop: "बोलना ख़त्म करें",
    asking: "माइक चालू करने की इजाज़त दें",
    blocked: "इस पेज के लिए माइक बंद है। फ़ोन की सेटिंग में चालू करें, या लिखकर भेजें।",
    unsupported: "इस फ़ोन पर यहाँ आवाज़ नहीं भर सकते। आप लिखकर भेज सकते हैं।",
    listening: "सुन रहे हैं…",
    again: "फिर से बोलें",
    yours: "आपकी आवाज़",
  },

  guest: {
    loading: "आपकी चिट्ठी खुल रही है…",
    offlineTitle: "इंटरनेट नहीं है",
    offlineBody: "इंटरनेट देखकर फिर से कोशिश करें।",
    tryAgain: "फिर से कोशिश करें",
    closedTitle: "यह चिट्ठी नहीं खुल सकती",
    closedBody: "यह लिंक अब बंद हो चुका है। नया लिंक माँग लीजिए।",
    listenTo: (name) => `${name} की आवाज़ सुनिए`,
    photoFrom: (name) => `${name} की भेजी फ़ोटो`,
    inLanguage: (language) => `${language} में`,
    findingWords: "शब्द लिखे जा रहे हैं…",
    readAloud: "पढ़कर सुनाइए",
    computerVoice: (name) => `यह कंप्यूटर की आवाज़ है, ${name} की नहीं।`,
    exactWords: (name) => `${name} के अपने शब्द`,
    replyTitle: (name) => `${name} को जवाब दीजिए`,
    replyByVoice: "बोलकर जवाब दें",
    writeBack: "लिखकर जवाब दें",
    writeLabel: "आपका जवाब",
    send: "भेजें",
    sending: "भेज रहे हैं…",
    cancel: "वापस जाएँ",
    sentTitle: (name) => `${name} तक पहुँच गया`,
    sentBody: "अब आप यह पेज बंद कर सकते हैं।",
    keptTitle: "आपके फ़ोन में सुरक्षित है",
    keptBody: "अभी इंटरनेट नहीं है। यह पेज खुला रखिए, इंटरनेट आते ही जवाब चला जाएगा।",
    replyAgain: "एक और जवाब भेजें",
    failed: "जवाब नहीं गया। फिर से कोशिश करें।",
    privacy: (name) =>
      `आपका जवाब सिर्फ़ ${name} को मिलेगा। Sarvam AI आपकी आवाज़ को शब्दों में लिखता है, ताकि ${name} पढ़ सकें।`,
  },
};
