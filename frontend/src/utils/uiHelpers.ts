import type { MeetingSummaryRow } from "../types/api";

export const DEFAULT_RECENT_LIMIT = 4;

export function getRecentMeetings(
  meetings: MeetingSummaryRow[],
  limit = DEFAULT_RECENT_LIMIT
): MeetingSummaryRow[] {
  if (limit <= 0) {
    return [];
  }
  return meetings.slice(0, limit);
}

export function extractDroppedFile(
  fileList: Pick<FileList, "length" | "item"> | File[] | null | undefined
): File | null {
  if (!fileList || fileList.length === 0) {
    return null;
  }
  if (Array.isArray(fileList)) {
    return fileList[0] ?? null;
  }
  return fileList.item(0);
}

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled]):not([type='hidden'])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(", ");

export function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)
  ).filter((el) => el.offsetParent !== null || el === document.activeElement);
}
