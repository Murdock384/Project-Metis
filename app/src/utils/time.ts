import dayjs from "dayjs";

/**
 * The scheduler works in naive local time, so the app sends local timestamps
 * without an offset. `toISOString()` would send UTC and shift the event.
 */
export function toLocalIso(value: Date | dayjs.Dayjs): string {
  return dayjs(value).format("YYYY-MM-DDTHH:mm:ss");
}

export function formatRange(start: string, end: string): string {
  return `${dayjs(start).format("HH:mm")} - ${dayjs(end).format("HH:mm")}`;
}

export function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours}h ${rest}m` : `${hours}h`;
}

export function formatDay(value: string | dayjs.Dayjs): string {
  const day = dayjs(value);
  const difference = day.startOf("day").diff(dayjs().startOf("day"), "day");
  if (difference === 0) return `Today, ${day.format("MMM D")}`;
  if (difference === 1) return `Tomorrow, ${day.format("MMM D")}`;
  return day.format("ddd, MMM D");
}

export function minutesBetween(start: string, end: string): number {
  return dayjs(end).diff(dayjs(start), "minute");
}

export function greeting(): string {
  const hour = dayjs().hour();
  if (hour < 12) return "Good morning";
  return hour < 18 ? "Good afternoon" : "Good evening";
}

/** Accepts "9:05" or "09:05"; returns null for anything that is not a time. */
export function parseTime(value: string): { hour: number; minute: number } | null {
  const match = /^(\d{1,2}):(\d{2})$/.exec(value.trim());
  if (!match) return null;
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  return hour < 24 && minute < 60 ? { hour, minute } : null;
}
