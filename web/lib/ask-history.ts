// Ask page answers kept in this browser tab only (sessionStorage), so a refresh does not lose them.
// Nothing goes to the database. One key per user + company; any other user's key is removed when
// the page loads, and all keys are removed on log out, so a shared laptop does not show the last
// person's answers. Closing the tab clears it too.
import type { AskResult } from "@/lib/api";

export type AskEntry = { question: string; result: AskResult; at: number };

const PREFIX = "gd-ask:";
const KEEP = 5;

const keyFor = (userId: string, companyId: string) => `${PREFIX}${userId}:${companyId}`;

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null; // blocked storage (some privacy modes)
  }
}

function prefixedKeys(s: Storage): string[] {
  const keys: string[] = [];
  for (let i = 0; i < s.length; i++) {
    const k = s.key(i);
    if (k?.startsWith(PREFIX)) keys.push(k);
  }
  return keys;
}

// Newest first. Drops other users' or companies' entries in this tab.
export function loadAskHistory(userId: string, companyId: string): AskEntry[] {
  const s = storage();
  if (!s) return [];
  const mine = keyFor(userId, companyId);
  for (const k of prefixedKeys(s)) if (k !== mine) s.removeItem(k);
  try {
    const data = JSON.parse(s.getItem(mine) ?? "[]");
    if (!Array.isArray(data)) return [];
    return data
      .filter((e) => typeof e?.question === "string" && e?.result && typeof e.result.answer === "string")
      .slice(0, KEEP);
  } catch {
    s.removeItem(mine);
    return [];
  }
}

export function saveAskHistory(userId: string, companyId: string, entries: AskEntry[]) {
  const s = storage();
  if (!s) return;
  try {
    s.setItem(keyFor(userId, companyId), JSON.stringify(entries.slice(0, KEEP)));
  } catch {
    // full or blocked: the answer still shows, it just won't survive a refresh
  }
}

export function clearAskHistory() {
  const s = storage();
  if (!s) return;
  for (const k of prefixedKeys(s)) s.removeItem(k);
}
