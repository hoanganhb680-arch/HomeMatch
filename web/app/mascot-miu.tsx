import { useId } from "react";

export type MascotState = "idle" | "search" | "warn" | "happy";

/**
 * Minimalist geometric House-Cat companion ("Miu Nhà") in HomeMatch Violet/Teal tokens.
 * Context-aware: prominent at Chatbot entry points & in Chat, retracted in F04 audit tables.
 */
export function MascotMiu({
  size = 44,
  state = "idle",
  className = "",
  decorative = true,
}: {
  size?: number;
  state?: MascotState;
  className?: string;
  decorative?: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  const roofId = `miu-roof-${uid}`;
  const faceId = `miu-face-${uid}`;

  return (
    <svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      className={`mascot-miu mascot-${state}${className ? " " + className : ""}`}
      aria-hidden={decorative || undefined}
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : "Trợ lý Miu AI của HomeMatch"}
    >
      <defs>
        <linearGradient id={roofId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#9476ed" />
          <stop offset="100%" stopColor="#5132ba" />
        </linearGradient>
        <linearGradient id={faceId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#f3efff" />
        </linearGradient>
      </defs>
      <circle cx="50" cy="52" r="44" fill="#eeeafe" />
      <path d="M18,46 L30,18 L48,32 L52,32 L70,18 L82,46 Z" fill={`url(#${roofId})`} />
      <path
        d="M14,47 L50,17 L86,47"
        fill="none"
        stroke="#442a98"
        strokeWidth="5.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect x="21" y="36" width="58" height="46" rx="22" fill={`url(#${faceId})`} stroke="#6442ce" strokeWidth="3" />
      <ellipse cx="30" cy="63" rx="5.5" ry="3" fill="#ffdcc2" />
      <ellipse cx="70" cy="63" rx="5.5" ry="3" fill="#ffdcc2" />

      {state === "happy" ? (
        <>
          <path d="M33,55 Q38,48 43,55" fill="none" stroke="#241f3b" strokeWidth="3.2" strokeLinecap="round" />
          <path d="M57,55 Q62,48 67,55" fill="none" stroke="#241f3b" strokeWidth="3.2" strokeLinecap="round" />
        </>
      ) : state === "warn" ? (
        <>
          <circle cx="38" cy="54" r="5" fill="#241f3b" />
          <line x1="31" y1="45" x2="43" y2="48" stroke="#241f3b" strokeWidth="3" strokeLinecap="round" />
          <circle cx="62" cy="54" r="5" fill="#241f3b" />
          <line x1="69" y1="45" x2="57" y2="48" stroke="#241f3b" strokeWidth="3" strokeLinecap="round" />
        </>
      ) : (
        <>
          <circle cx={state === "search" ? 40 : 38} cy={state === "search" ? 53 : 54} r="5" fill="#241f3b" />
          <circle cx={state === "search" ? 42 : 40} cy={state === "search" ? 51 : 52} r="1.8" fill="#ffffff" />
          <circle cx={state === "search" ? 64 : 62} cy={state === "search" ? 53 : 54} r="5" fill="#241f3b" />
          <circle cx={state === "search" ? 66 : 64} cy={state === "search" ? 51 : 52} r="1.8" fill="#ffffff" />
        </>
      )}

      <polygon points="47,60 53,60 50,64" fill="#6442ce" />
      <path d="M44,67 Q50,72 56,67" fill="none" stroke="#241f3b" strokeWidth="2.4" strokeLinecap="round" />

      {state === "warn" ? (
        <g>
          <circle cx="79" cy="76" r="14" fill="#f59e0b" stroke="#ffffff" strokeWidth="3" />
          <rect x="77.2" y="69" width="3.6" height="8" rx="1.8" fill="#ffffff" />
          <circle cx="79" cy="81" r="2" fill="#ffffff" />
        </g>
      ) : state === "happy" ? (
        <g>
          <circle cx="79" cy="76" r="14" fill="#0b6e69" stroke="#ffffff" strokeWidth="3" />
          <path
            d="M73,76 L77.5,80.5 L86,71.5"
            fill="none"
            stroke="#ffffff"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      ) : state === "search" ? (
        <g>
          <circle cx="79" cy="76" r="14" fill="#6442ce" stroke="#ffffff" strokeWidth="3" />
          <circle cx="77.5" cy="74.5" r="4.5" fill="none" stroke="#ffffff" strokeWidth="2.4" />
          <line x1="81" y1="78" x2="85" y2="82" stroke="#ffffff" strokeWidth="2.4" strokeLinecap="round" />
        </g>
      ) : (
        <g>
          <circle cx="79" cy="76" r="13" fill="#0b6e69" stroke="#ffffff" strokeWidth="2.8" />
          <path d="M79,69 L81,74 L86,76 L81,78 L79,83 L77,78 L72,76 L77,74 Z" fill="#ffffff" />
        </g>
      )}
    </svg>
  );
}
