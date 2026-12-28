import type { ReactNode } from "react";

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      {children}
    </svg>
  );
}

export const PlusIcon = () => (
  <Icon>
    <path d="M8 3v10M3 8h10" />
  </Icon>
);

export const ArrowUpIcon = () => (
  <Icon>
    <path d="M8 13V3.5M3.75 7.5 8 3.25l4.25 4.25" />
  </Icon>
);

export const PaperclipIcon = () => (
  <Icon>
    <path d="m13 7.25-5.4 5.4a3.1 3.1 0 0 1-4.4-4.4l5.75-5.7a2.05 2.05 0 0 1 2.9 2.9l-5.7 5.7a1 1 0 0 1-1.45-1.45L9.6 4.85" />
  </Icon>
);

export const CloseIcon = () => (
  <Icon>
    <path d="m4 4 8 8M12 4l-8 8" />
  </Icon>
);

export const MenuIcon = () => (
  <Icon>
    <path d="M2.5 5.5h11M2.5 10.5h11" />
  </Icon>
);

export const ChevronIcon = () => (
  <Icon>
    <path d="m6 3.5 4.5 4.5L6 12.5" />
  </Icon>
);

export const ChartIcon = () => (
  <Icon>
    <path d="M3.5 13V8.5M8 13V3M12.5 13V6" />
  </Icon>
);

export const DiceIcon = () => (
  <Icon>
    <rect x="2.5" y="2.5" width="11" height="11" rx="2.5" />
    <path d="M5.75 5.75h.01M10.25 5.75h.01M8 8h.01M5.75 10.25h.01M10.25 10.25h.01" />
  </Icon>
);

export const DownloadIcon = () => (
  <Icon>
    <path d="M8 2.5v7.75M4.5 7 8 10.5 11.5 7M3 13.25h10" />
  </Icon>
);

/** A disc, half filled: turns over when the theme changes. */
export const ThemeIcon = () => (
  <Icon>
    <circle cx="8" cy="8" r="5.75" />
    <path className="icon-fill" d="M8 2.25a5.75 5.75 0 0 1 0 11.5z" />
  </Icon>
);
