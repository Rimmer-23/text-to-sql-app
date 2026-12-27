import type { ChatSummary } from "./types";

export interface ChatGroup {
  label: string;
  chats: ChatSummary[];
}

/** Splits chats (already newest first) by calendar day in the user's time zone. */
export function groupChatsByAge(chats: ChatSummary[], now = new Date()): ChatGroup[] {
  const groups: ChatGroup[] = [];
  for (const chat of chats) {
    const label = ageLabel(new Date(chat.updated_at), now);
    const last = groups.at(-1);
    if (last?.label === label) {
      last.chats.push(chat);
    } else {
      groups.push({ label, chats: [chat] });
    }
  }
  return groups;
}

function ageLabel(date: Date, now: Date): string {
  // Midnights are compared, and rounded because a day with a clock change isn't 24 hours.
  const days = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days <= 7) return "Previous 7 days";
  return "Older";
}

const startOfDay = (date: Date) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
