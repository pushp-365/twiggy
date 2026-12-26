export default function TwiggyLogo({ size = 38, showWordmark = true, light = false }) {
  return (
    <span className={`twiggy-logo-wrap ${light ? "light" : ""}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="twiggy-logo-svg"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="twiggyLogoGrad" x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#FFC83D" />
            <stop offset="100%" stopColor="#F97316" />
          </linearGradient>
        </defs>
        <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#twiggyLogoGrad)" />
        <rect x="12" y="44" width="40" height="5" rx="2.5" fill="#29251F" />
        <path
          d="M16 42C16 32.059 23.163 24 32 24C40.837 24 48 32.059 48 42H16Z"
          fill="#FFF8ED"
          stroke="#29251F"
          strokeWidth="2.6"
          strokeLinejoin="round"
        />
        <circle cx="32" cy="21" r="3" fill="#29251F" />
        <path
          d="M22.5 36.5C23.6 32.2 26.8 29 30.8 28.4"
          stroke="#F97316"
          strokeWidth="2.6"
          strokeLinecap="round"
        />
        <path
          d="M44 10L45.4 14.1L49.5 15.5L45.4 16.9L44 21L42.6 16.9L38.5 15.5L42.6 14.1L44 10Z"
          fill="#29251F"
        />
        <path
          d="M20 14L20.8 16.4L23.2 17.2L20.8 18L20 20.4L19.2 18L16.8 17.2L19.2 16.4L20 14Z"
          fill="#FFF8ED"
        />
      </svg>
      {showWordmark && (
        <span className="twiggy-logo-text">
          twiggy<span className="twiggy-logo-dot">.</span>
        </span>
      )}
    </span>
  );
}
