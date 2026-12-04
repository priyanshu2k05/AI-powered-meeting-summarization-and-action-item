import type {
  ActionItemEditInput,
  ApiErrorBody,
  DeleteMeetingResponse,
  ExportFormat,
  HealthResponse,
  JobCreatedResponse,
  JobStatusResponse,
  MeetingDetailResponse,
  MeetingSummaryRow,
} from "../types/api";

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = "ApiClientError";
    this.code = code;
    this.status = status;
  }
}

async function parseJsonOrError<T>(response: Response): Promise<T> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    if (
      payload &&
      typeof payload === "object" &&
      "code" in payload &&
      "message" in payload
    ) {
      const err = payload as ApiErrorBody;
      throw new ApiClientError(err.code, err.message, response.status);
    }
    throw new ApiClientError(
      "request_failed",
      `Server returned HTTP ${response.status}.`,
      response.status
    );
  }

  return payload as T;
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch("/api/health", { signal });
  return parseJsonOrError<HealthResponse>(response);
}

export async function listMeetings(
  signal?: AbortSignal
): Promise<MeetingSummaryRow[]> {
  const response = await fetch("/api/meetings", { signal });
  return parseJsonOrError<MeetingSummaryRow[]>(response);
}

export async function getMeetingDetail(
  meetingId: number,
  signal?: AbortSignal
): Promise<MeetingDetailResponse> {
  const response = await fetch(`/api/meetings/${meetingId}`, { signal });
  return parseJsonOrError<MeetingDetailResponse>(response);
}

export async function createAudioJob(file: File): Promise<JobCreatedResponse> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch("/api/jobs/audio", {
    method: "POST",
    body: form,
  });
  return parseJsonOrError<JobCreatedResponse>(response);
}

export async function createPastedTextJob(
  text: string,
  sourceName = "pasted_transcript"
): Promise<JobCreatedResponse> {
  const response = await fetch("/api/jobs/text", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, source_name: sourceName }),
  });
  return parseJsonOrError<JobCreatedResponse>(response);
}

export async function createTranscriptFileJob(
  file: File
): Promise<JobCreatedResponse> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch("/api/jobs/text", {
    method: "POST",
    body: form,
  });
  return parseJsonOrError<JobCreatedResponse>(response);
}

export async function getJobStatus(
  jobId: string,
  signal?: AbortSignal
): Promise<JobStatusResponse> {
  const response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`, {
    signal,
  });
  return parseJsonOrError<JobStatusResponse>(response);
}

export async function replaceActionItems(
  meetingId: number,
  items: ActionItemEditInput[]
): Promise<MeetingDetailResponse> {
  const response = await fetch(`/api/meetings/${meetingId}/action-items`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items }),
  });
  return parseJsonOrError<MeetingDetailResponse>(response);
}

export async function deleteMeeting(
  meetingId: number
): Promise<DeleteMeetingResponse> {
  const response = await fetch(`/api/meetings/${meetingId}`, {
    method: "DELETE",
  });
  return parseJsonOrError<DeleteMeetingResponse>(response);
}

export function getExportUrl(meetingId: number, format: ExportFormat): string {
  return `/api/meetings/${meetingId}/export?format=${encodeURIComponent(format)}`;
}
