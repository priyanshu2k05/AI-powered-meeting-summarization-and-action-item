import "./HeroSection.css";

interface HeroSectionProps {
  onStartNewNote: () => void;
}

export function HeroSection({ onStartNewNote }: HeroSectionProps) {
  return (
    <section className="hero" aria-labelledby="hero-heading">
      <div className="hero__left">
        <div className="hero__eyebrow-row">
          <span className="hero__eyebrow">Meeting notes you can trust</span>
          <span className="hero__eyebrow-line" aria-hidden="true" />
        </div>

        <h1 id="hero-heading" className="hero__title">
          Notes you can check
        </h1>

        <p className="hero__copy">
          Turn a recording or transcript into decisions and action items, each
          linked to the exact sentence it came from.
        </p>

        <button
          type="button"
          className="btn btn-primary hero__cta"
          onClick={onStartNewNote}
        >
          <span>Start a new note</span>
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M3 8H12.5M12.5 8L8.5 4M12.5 8L8.5 12"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>

      <div className="hero__center">
        <div className="hero__display-backdrop" aria-hidden="true">
          <span>CLEARER</span>
          <span>MEETINGS</span>
        </div>

        <div className="hero__artwork-wrap">
          <svg
            className="hero__artwork-svg"
            viewBox="0 0 360 220"
            role="img"
            aria-label="Stylized transcript card showing speaker timestamps and a highlighted verified quote"
          >
            <rect
              x="12"
              y="18"
              width="336"
              height="186"
              rx="22"
              fill="#F4F6E8"
              stroke="#556854"
              strokeWidth="1.5"
            />
            <circle cx="36" cy="42" r="4" fill="#789575" />
            <circle cx="50" cy="42" r="4" fill="#789575" />
            <circle cx="64" cy="42" r="4" fill="#789575" />
            <rect x="248" y="34" width="80" height="16" rx="8" fill="#DCE7D1" />
            <path
              d="M260 42L263 45L269 39"
              stroke="#1D5E2A"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <rect x="275" y="40" width="42" height="4" rx="2" fill="#1D5E2A" />

            <line
              x1="28"
              y1="62"
              x2="332"
              y2="62"
              stroke="#556854"
              strokeOpacity="0.28"
              strokeWidth="1"
            />

            {/* Row 1: muted timestamp + speaker bar */}
            <rect x="28" y="76" width="38" height="12" rx="6" fill="#D6DEC4" />
            <rect x="76" y="78" width="184" height="8" rx="4" fill="#1A2B1D" fillOpacity="0.25" />

            {/* Row 2: Highlighted Evidence Trail quote strip in Warm Amber */}
            <rect
              x="24"
              y="102"
              width="312"
              height="52"
              rx="14"
              fill="#F5E2B2"
              stroke="#8A4500"
              strokeWidth="1.2"
            />
            <rect x="36" y="114" width="42" height="12" rx="6" fill="#E5E8CE" />
            <rect x="88" y="116" width="224" height="8" rx="4" fill="#1A2B1D" />
            <rect x="88" y="132" width="168" height="8" rx="4" fill="#1A2B1D" fillOpacity="0.82" />

            {/* Row 3: calm bottom transcript bars */}
            <rect x="28" y="170" width="38" height="12" rx="6" fill="#D6DEC4" />
            <rect x="76" y="172" width="212" height="8" rx="4" fill="#1A2B1D" fillOpacity="0.25" />
          </svg>
        </div>
      </div>

      <ul className="hero__pillars" aria-label="Core capabilities">
        <li className="hero-pillar">
          <span className="hero-pillar__badge" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
              <path
                d="M4 5.5H16V13.5H8.5L5 16.5V13.5H4V5.5Z"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinejoin="round"
              />
              <path
                d="M7.2 9.7L9.1 11.6L12.8 7.9"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="hero-pillar__label">
            Verified
            <br />
            quotes
          </span>
        </li>

        <li className="hero-pillar">
          <span className="hero-pillar__badge" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
              <circle
                cx="10"
                cy="7"
                r="2.8"
                stroke="currentColor"
                strokeWidth="1.5"
              />
              <path
                d="M4.5 16C5.3 13.3 7.4 12 10 12C12.6 12 14.7 13.3 15.5 16"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <span className="hero-pillar__label">
            Clear
            <br />
            owners
          </span>
        </li>

        <li className="hero-pillar">
          <span className="hero-pillar__badge" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
              <path
                d="M13.5 4.2L15.8 6.5L7.6 14.7L4.5 15.5L5.3 12.4L13.5 4.2Z"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="hero-pillar__label">
            Edit
            <br />
            anything
          </span>
        </li>
      </ul>
    </section>
  );
}
