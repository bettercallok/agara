import { useWords } from "../../voice/words";

const en = {
  title: "Google Calendar",
  why: "Your agent can then tell you what you have planned, only offer times when you're free, and add a Google Meet link to your calls. Nobody else sees your calendar.",
  connect: "Connect Google Calendar",
  connected: (email: string | null) => (email ? `Connected as ${email}` : "Connected"),
  disconnect: "Disconnect",
  failed: "Your calendar wasn't connected. Please try again.",
  incomplete:
    "Google needs both calendar boxes ticked. Please try again, and tick them on Google's page.",
};

const hi: typeof en = {
  title: "Google Calendar",
  why: "फिर एजेंट बता सकेगा कि आपका क्या प्लान है, सिर्फ़ आपके ख़ाली समय सुझाएगा, और कॉल में Google Meet का लिंक जोड़ेगा। आपका कैलेंडर किसी और को नहीं दिखता।",
  connect: "Google Calendar जोड़ें",
  connected: (email) => (email ? `${email} से जुड़ा है` : "जुड़ा है"),
  disconnect: "हटाएँ",
  failed: "कैलेंडर नहीं जुड़ पाया। फिर से कोशिश कीजिए।",
  incomplete: "Google के पेज पर कैलेंडर के दोनों बॉक्स चुनने होंगे। फिर से कोशिश कीजिए।",
};

export const useCalendarWords = () => (useWords().locale.startsWith("hi") ? hi : en);
