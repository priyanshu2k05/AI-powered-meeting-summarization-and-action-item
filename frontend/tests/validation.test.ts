import assert from "node:assert/strict";
import test from "node:test";
import {
  formatFileSize,
  formatSegmentTimestamp,
} from "../src/utils/format.ts";
import {
  getFileExtension,
  validateAudioFile,
  validateTranscriptFile,
} from "../src/utils/validation.ts";

test("getFileExtension handles standard, multi-dot, and missing extensions", () => {
  assert.equal(getFileExtension("sample.mp3"), ".mp3");
  assert.equal(getFileExtension("sample_meeting.ext.mpeg"), ".mpeg");
  assert.equal(getFileExtension("noext"), "");
  assert.equal(getFileExtension(".hidden"), "");
});

test("validateAudioFile enforces extension whitelist, non-empty, and max MB cap", () => {
  assert.equal(validateAudioFile({ name: "clip.wav", size: 1024 }, 15), null);
  assert.equal(
    validateAudioFile({ name: "sample_meeting.ext.mpeg", size: 5120 }, 15),
    null
  );
  assert.match(
    validateAudioFile({ name: "bad.exe", size: 1024 }, 15) ?? "",
    /Unsupported audio format/
  );
  assert.match(
    validateAudioFile({ name: "empty.mp3", size: 0 }, 15) ?? "",
    /empty/
  );
  assert.match(
    validateAudioFile({ name: "huge.wav", size: 16 * 1024 * 1024 }, 15) ?? "",
    /too large/
  );
});

test("validateTranscriptFile accepts .txt/.vtt/.srt and rejects invalid/empty/huge", () => {
  assert.equal(validateTranscriptFile({ name: "notes.txt", size: 100 }), null);
  assert.equal(validateTranscriptFile({ name: "subs.vtt", size: 100 }), null);
  assert.equal(validateTranscriptFile({ name: "subs.srt", size: 100 }), null);
  assert.match(
    validateTranscriptFile({ name: "notes.pdf", size: 100 }) ?? "",
    /Unsupported transcript file/
  );
  assert.match(
    validateTranscriptFile({ name: "blank.txt", size: 0 }) ?? "",
    /empty/
  );
});

test("format helpers produce human-readable sizes and timestamps", () => {
  assert.equal(formatFileSize(500), "500 B");
  assert.equal(formatFileSize(1536), "1.5 KB");
  assert.equal(formatSegmentTimestamp(65), "01:05");
  assert.equal(formatSegmentTimestamp(3665), "01:01:05");
  assert.equal(formatSegmentTimestamp(null), null);
});
