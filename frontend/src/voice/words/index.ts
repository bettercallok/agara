import { createContext, useContext } from "react";
import { en, type Words } from "./en";
import { hi } from "./hi";

export type { Words };

/** English until a language has its own file. */
export function wordsFor(language: string | undefined): Words {
  return language?.startsWith("hi") ? hi : en;
}

const WordsContext = createContext<Words>(en);
export const WordsProvider = WordsContext.Provider;
export const useWords = () => useContext(WordsContext);
