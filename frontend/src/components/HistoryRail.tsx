import type { MeetingSummaryRow } from "../types/api";
import { canDeleteMeeting } from "../utils/auth";
import { formatShortDate } from "../utils/format";
import "./HistoryRail.css";

interface HistoryRailProps {
  meetings: MeetingSummaryRow[];
  loading: boolean;
  loadError: string | null;
  selectedMeetingId: number | null;
  searchQuery: string;
  demoReadOnly?: boolean;
  onSearchChange: (value: string) => void;
  onSelectMeeting: (meetingId: number) => void;
  onRequestDelete: (meeting: MeetingSummaryRow) => void;
  onRetryLoad: () => void;
}

export function HistoryRail({
  meetings,
  loading,
  loadError,
  selectedMeetingId,
  searchQuery,
  demoReadOnly = false,
  onSearchChange,
  onSelectMeeting,
  onRequestDelete,
  onRetryLoad,
}: HistoryRailProps) {
  const normalizedQuery = searchQuery.trim().toLowerCase();
  const filteredMeetings = normalizedQuery
    ? meetings.filter(
        (m) =>
          m.title.toLowerCase().includes(normalizedQuery) ||
          m.source_name.toLowerCase().includes(normalizedQuery)
      )
    : meetings;

  return (
    <div className="history-list-wrap">
      <div>
        <label htmlFor="history-search" className="sr-only">
          Search saved meetings
        </label>
        <input
          id="history-search"
          type="search"
          className="history-rail__search"
          placeholder="Search titles..."
          value={searchQuery}
          onChange={(event) => onSearchChange(event.target.value)}
        />
      </div>

      <nav className="history-rail__nav" aria-label="Saved meetings">
        {loading && meetings.length === 0 && (
          <div className="history-rail__empty" role="status">
            Loading saved meetings...
          </div>
        )}

        {!loading && loadError && (
          <div className="history-rail__error" role="alert">
            <p>{loadError}</p>
            <button type="button" className="btn btn-sm" onClick={onRetryLoad}>
              Retry
            </button>
          </div>
        )}

        {!loading && !loadError && filteredMeetings.length === 0 && (
          <div className="history-rail__empty">
            {normalizedQuery
              ? `No meetings match "${searchQuery.trim()}".`
              : "No saved meetings yet. Process an audio recording or transcript to save your first note."}
          </div>
        )}

        {filteredMeetings.length > 0 && (
          <ul className="history-items">
            {filteredMeetings.map((meeting) => {
              const isSelected = selectedMeetingId === meeting.id;
              return (
                <li
                  key={meeting.id}
                  className={`history-item ${
                    isSelected ? "history-item--selected" : ""
                  }`}
                >
                  <button
                    type="button"
                    className="history-item__select"
                    aria-current={isSelected ? "page" : undefined}
                    onClick={() => onSelectMeeting(meeting.id)}
                  >
                    <span className="history-item__title">{meeting.title}</span>
                    <span className="history-item__meta tabular">
                      {formatShortDate(meeting.created_at)} ·{" "}
                      {meeting.source_type}
                    </span>
                  </button>
                  {canDeleteMeeting(demoReadOnly) && (
                    <button
                      type="button"
                      className="history-item__delete"
                      aria-label={`Delete ${meeting.title}`}
                      title="Delete meeting"
                      onClick={() => onRequestDelete(meeting)}
                    >
                      Delete
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </nav>
    </div>
  );
}
