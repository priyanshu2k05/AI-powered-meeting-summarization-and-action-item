export const SUPPORTED_AUDIO_EXTENSIONS = [
  ".wav",
  ".mp3",
  ".mpeg",
  ".mpga",
  ".aac",
  ".aiff",
  ".aif",
  ".ogg",
  ".oga",
  ".flac",
  ".m4a",
  ".opus",
  ".webm",
] as const;

export const SUPPORTED_TEXT_EXTENSIONS = [".txt", ".vtt", ".srt"] as const;

export const MAX_TEXT_UPLOAD_BYTES = 10 * 1024 * 1024;

export function getFileExtension(filename: string): string {
  const dotIdx = filename.lastIndexOf(".");
  if (dotIdx <= 0 || dotIdx === filename.length - 1) {
    return "";
  }
  return filename.slice(dotIdx).toLowerCase();
}

export function validateAudioFile(
  file: Pick<File, "name" | "size">,
  maxAudioMb: number
): string | null {
  const ext = getFileExtension(file.name);
  if (
    !SUPPORTED_AUDIO_EXTENSIONS.includes(
      ext as (typeof SUPPORTED_AUDIO_EXTENSIONS)[number]
    )
  ) {
    return `Unsupported audio format "${ext || "(none)"}". Supported formats: ${SUPPORTED_AUDIO_EXTENSIONS.join(", ")}.`;
  }
  if (file.size === 0) {
    return "Selected audio file is empty.";
  }
  const maxBytes = maxAudioMb * 1024 * 1024;
  if (file.size > maxBytes) {
    return `Audio file is too large (${(file.size / (1024 * 1024)).toFixed(1)} MB). Maximum allowed size is ${maxAudioMb} MB.`;
  }
  return null;
}

export function validateTranscriptFile(
  file: Pick<File, "name" | "size">
): string | null {
  const ext = getFileExtension(file.name);
  if (
    !SUPPORTED_TEXT_EXTENSIONS.includes(
      ext as (typeof SUPPORTED_TEXT_EXTENSIONS)[number]
    )
  ) {
    return `Unsupported transcript file "${ext || "(none)"}". Choose a .txt, .vtt, or .srt file.`;
  }
  if (file.size === 0) {
    return "Selected transcript file is empty.";
  }
  if (file.size > MAX_TEXT_UPLOAD_BYTES) {
    return "Transcript file exceeds the 10 MB upload limit.";
  }
  return null;
}
