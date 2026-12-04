import assert from "node:assert/strict";
import test from "node:test";
import type { MeetingSummaryRow } from "../src/types/api.ts";
import {
  extractDroppedFile,
  getRecentMeetings,
} from "../src/utils/uiHelpers.ts";

test("getRecentMeetings slices up to requested limit preserving order", () => {
  const rows: MeetingSummaryRow[] = Array.from({ length: 6 }, (_, i) => ({
    id: i + 1,
    title: `Meeting ${i + 1}`,
    created_at: `2026-12-04T10:0${i}:00Z`,
    source_type: "audio",
    source_name: `m${i + 1}.mp3`,
    updated_at: `2026-12-04T10:0${i}:00Z`,
  }));

  const recent = getRecentMeetings(rows, 4);
  assert.equal(recent.length, 4);
  assert.deepEqual(
    recent.map((r) => r.id),
    [1, 2, 3, 4]
  );
  assert.deepEqual(getRecentMeetings(rows, 0), []);
});

test("extractDroppedFile safely returns first file or null", () => {
  assert.equal(extractDroppedFile(null), null);
  assert.equal(extractDroppedFile([]), null);
  const fakeFile = { name: "standup.mp3" } as File;
  assert.equal(extractDroppedFile([fakeFile]), fakeFile);
});
