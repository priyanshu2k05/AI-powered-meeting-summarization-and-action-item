import type {
  ActionItemEditInput,
  ActionItemResponse,
  EvidenceSpan,
  TranscriptSegment,
} from "../types/api";

export interface HighlightSegmentPart {
  text: string;
  highlighted: boolean;
}

export interface RenderedTranscriptLine {
  index: number;
  start: number | null;
  speaker: string | null;
  parts: HighlightSegmentPart[];
  hasHighlight: boolean;
}

export type ActionItemFilter = "all" | "unassigned" | "needs_checking";

export function sliceSegmentsWithSpan(
  segments: TranscriptSegment[],
  span: EvidenceSpan | null
): RenderedTranscriptLine[] {
  let cursor = 0;

  return segments.map((seg, index) => {
    const prefixLen = seg.speaker ? seg.speaker.length + 2 : 0;
    const lineLen = prefixLen + seg.text.length;
    const textStart = cursor + prefixLen;
    const textEnd = cursor + lineLen;

    // Advance past full line plus the "\n" joiner used by Transcript.full_text.
    cursor = textEnd + 1;

    if (!span || span.end <= textStart || span.start >= textEnd) {
      return {
        index,
        start: seg.start,
        speaker: seg.speaker,
        parts: [{ text: seg.text, highlighted: false }],
        hasHighlight: false,
      };
    }

    const relStart = Math.max(0, span.start - textStart);
    const relEnd = Math.min(seg.text.length, span.end - textStart);

    if (relEnd <= relStart) {
      return {
        index,
        start: seg.start,
        speaker: seg.speaker,
        parts: [{ text: seg.text, highlighted: false }],
        hasHighlight: false,
      };
    }

    const parts: HighlightSegmentPart[] = [];
    if (relStart > 0) {
      parts.push({ text: seg.text.slice(0, relStart), highlighted: false });
    }
    parts.push({ text: seg.text.slice(relStart, relEnd), highlighted: true });
    if (relEnd < seg.text.length) {
      parts.push({ text: seg.text.slice(relEnd), highlighted: false });
    }

    return {
      index,
      start: seg.start,
      speaker: seg.speaker,
      parts,
      hasHighlight: true,
    };
  });
}

export function needsVerification(item: ActionItemResponse): boolean {
  return !item.grounded || item.owner_cleared;
}

export function filterActionItems(
  items: ActionItemResponse[],
  filter: ActionItemFilter
): Array<{ item: ActionItemResponse; originalIndex: number }> {
  return items
    .map((item, originalIndex) => ({ item, originalIndex }))
    .filter(({ item }) => {
      if (filter === "unassigned") {
        return item.owner === null;
      }
      if (filter === "needs_checking") {
        return needsVerification(item);
      }
      return true;
    });
}

export function toReplacementPayload(
  items: ActionItemResponse[]
): ActionItemEditInput[] {
  return items.map((item, idx) => ({
    source_index: idx,
    task: item.task,
    owner: item.owner,
    deadline_text: item.deadline_text,
    priority: item.priority,
  }));
}
