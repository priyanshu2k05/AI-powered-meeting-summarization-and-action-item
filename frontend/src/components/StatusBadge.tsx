interface StatusBadgeProps {
  verified: boolean;
  verifiedLabel?: string;
  cautionLabel?: string;
}

export function StatusBadge({
  verified,
  verifiedLabel = "Quote found in the transcript",
  cautionLabel = "Check this one",
}: StatusBadgeProps) {
  return (
    <span
      className={`status-badge ${
        verified ? "status-badge--verified" : "status-badge--caution"
      }`}
    >
      {verified ? (
        <svg
          width="14"
          height="14"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M3.5 8.5L6.5 11.5L12.5 4.5"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      ) : (
        <svg
          width="14"
          height="14"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M8 2.5L14 13H2L8 2.5Z"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinejoin="round"
          />
          <path
            d="M8 6.2V9.3"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="8" cy="11.3" r="0.8" fill="currentColor" />
        </svg>
      )}
      <span>{verified ? verifiedLabel : cautionLabel}</span>
    </span>
  );
}
