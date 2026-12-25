/** "Sunday, 27 December". The full date, as Hindi has one word for tomorrow and yesterday. */
export const dayOf = (start: string, locale: string): string =>
  new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long" }).format(
    new Date(start),
  );

/** "7:00 pm", or "शाम 7:00 बजे", which is how the time is said in Hindi. */
export function clockOf(start: string, locale: string): string {
  const date = new Date(start);
  const clock: Intl.DateTimeFormatOptions = { hour: "numeric", minute: "2-digit" };
  if (!locale.startsWith("hi")) return new Intl.DateTimeFormat(locale, clock).format(date);
  return `${new Intl.DateTimeFormat(locale, { ...clock, dayPeriod: "short" }).format(date)} बजे`;
}

export const whenOf = (start: string, locale: string): string =>
  `${dayOf(start, locale)}, ${clockOf(start, locale)}`;
