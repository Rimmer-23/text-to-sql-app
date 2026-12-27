import type { CSSProperties } from "react";

// A table: a header bar over two rows of three cells.
const CELLS = [0, 1, 2, 3, 4, 5].map((index) => ({
  x: 2 + (index % 3) * 7,
  y: 9 + Math.floor(index / 3) * 7,
}));

/** The logo, and the assistant's face: its cells ripple while an answer is being worked out. */
export function Mark({ state }: { state?: "assembling" | "thinking" }) {
  return (
    <svg className="mark" viewBox="0 0 24 24" aria-hidden="true" data-state={state}>
      <rect className="mark-cell" x="2" y="2" width="20" height="5" rx="1.25" />
      {CELLS.map(({ x, y }, index) => (
        <rect
          key={index}
          className="mark-cell"
          style={{ "--i": index + 1 } as CSSProperties}
          x={x}
          y={y}
          width="6"
          height="6"
          rx="1.25"
        />
      ))}
    </svg>
  );
}
