export type PriorityLevel = "high" | "medium" | "low" | "not_stated";
export type JobStatus = "queued" | "running" | "done" | "failed";
export type JobStage = "Transcribing" | "Analyzing" | "Saving";
export type ExportFormat = "md" | "pdf" | "json";

export interface ApiErrorBody {
  code: string;
  message: string;
}

export interface HealthResponse {
  ok: boolean;
  api_key_configured: boolean;
  max_audio_mb: number;
  version: string;
}

export interface AuthStatusResponse {
  auth_required: boolean;
  authenticated: boolean;
  demo_readonly: boolean;
  deployed_mode: boolean;
}

export interface JobCreatedResponse {
  job_id: string;
}

export interface JobStatusResponse {
  job_id: string;
  status: JobStatus;
  stage: JobStage | null;
  meeting_id: number | null;
  error: ApiErrorBody | null;
}

export interface EvidenceSpan {
  start: number;
  end: number;
}

export interface TranscriptSegment {
  start: number | null;
  end: number | null;
  speaker: string | null;
  text: string;
}

export interface TranscriptResponse {
  segments: TranscriptSegment[];
  source_type: string;
  source_name: string;
  full_text: string;
}

export interface DecisionResponse {
  text: string;
  evidence_quote: string;
  grounded: boolean;
  evidence_span: EvidenceSpan | null;
}

export interface ActionItemResponse {
  task: string;
  owner: string | null;
  deadline_text: string | null;
  priority: PriorityLevel;
  evidence_quote: string;
  grounded: boolean;
  owner_verified: boolean;
  owner_cleared: boolean;
  user_edited: boolean;
  evidence_span: EvidenceSpan | null;
}

export interface GroundingStats {
  decisions_grounded: number;
  decisions_ungrounded: number;
  action_items_grounded: number;
  action_items_ungrounded: number;
  owners_verified: number;
  owners_cleared: number;
}

export interface MeetingAnalysisResponse {
  title: string | null;
  summary: string;
  key_points: string[];
  decisions: DecisionResponse[];
  action_items: ActionItemResponse[];
  open_questions: string[];
  next_meeting: string | null;
  grounding_stats: GroundingStats;
}

export interface MeetingSummaryRow {
  id: number;
  title: string;
  created_at: string;
  source_type: string;
  source_name: string;
  updated_at: string;
}

export interface MeetingDetailResponse {
  id: number;
  title: string;
  created_at: string;
  source_type: string;
  source_name: string;
  transcript: TranscriptResponse;
  analysis: MeetingAnalysisResponse;
  llm_model: string;
  transcribe_model: string;
  updated_at: string;
}

export interface ActionItemEditInput {
  source_index: number | null;
  task: string;
  owner: string | null;
  deadline_text: string | null;
  priority: PriorityLevel;
}

export interface DeleteMeetingResponse {
  deleted: boolean;
  id: number;
}
