import assert from "node:assert/strict";
import test from "node:test";
import type { ActionItemResponse, TranscriptSegment } from "../src/types/api.ts";
import {
  filterActionItems,
  sliceSegmentsWithSpan,
  toReplacementPayload,
} from "../src/utils/evidence.ts";

test("sliceSegmentsWithSpan aligns character offsets with Transcript.full_text", () => {
  const segments: TranscriptSegment[] = [
    { start: 0, end: 5, speaker: "Priya", text: "Launch beta on July 10." },
    { start: 5, end: 10, speaker: null, text: "Rahul fixes login bug." },
  ];
  // "Priya: Launch beta on July 10.\nRahul fixes login bug."
  // "Launch beta" starts at index 7, length 11 -> [7, 18)
  const lines = sliceSegmentsWithSpan(segments, { start: 7, end: 18 });
  assert.equal(lines[0].hasHighlight, true);
  assert.deepEqual(lines[0].parts, [
    { text: "Launch beta", highlighted: true },
    { text: " on July 10.", highlighted: false },
  ]);
  assert.equal(lines[1].hasHighlight, false);

  // Span on second segment without speaker
  const secondStart = "Priya: Launch beta on July 10.\n".length;
  const secondLines = sliceSegmentsWithSpan(segments, {
    start: secondStart + 6,
    end: secondStart + 21,
  });
  assert.equal(secondLines[0].hasHighlight, false);
  assert.equal(secondLines[1].hasHighlight, true);
  assert.deepEqual(secondLines[1].parts, [
    { text: "Rahul ", highlighted: false },
    { text: "fixes login bug", highlighted: true },
    { text: ".", highlighted: false },
  ]);
});

test("filterActionItems filters unassigned and needs_checking cleanly", () => {
  const items: ActionItemResponse[] = [
    {
      task: "Fix bug",
      owner: "Rahul",
      deadline_text: "Wed",
      priority: "high",
      evidence_quote: "Fix bug",
      grounded: true,
      owner_verified: true,
      owner_cleared: false,
      user_edited: false,
      evidence_span: { start: 0, end: 7 },
    },
    {
      task: "Check docs",
      owner: null,
      deadline_text: null,
      priority: "not_stated",
      evidence_quote: "Missing",
      grounded: false,
      owner_verified: false,
      owner_cleared: true,
      user_edited: false,
      evidence_span: null,
    },
  ];

  assert.equal(filterActionItems(items, "all").length, 2);
  const unassigned = filterActionItems(items, "unassigned");
  assert.equal(unassigned.length, 1);
  assert.equal(unassigned[0].originalIndex, 1);

  const needsCheck = filterActionItems(items, "needs_checking");
  assert.equal(needsCheck.length, 1);
  assert.equal(needsCheck[0].item.task, "Check docs");

  const payload = toReplacementPayload(items);
  assert.equal(payload[0].source_index, 0);
  assert.equal(payload[1].source_index, 1);
});
