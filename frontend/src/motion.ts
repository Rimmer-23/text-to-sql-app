import type { Transition } from "motion/react";

/** The one spring behind every larger movement, so the interface moves as a single thing. */
export const SPRING: Transition = { type: "spring", visualDuration: 0.45, bounce: 0.14 };

export const EASE_OUT: Transition = { duration: 0.3, ease: [0.2, 0.8, 0.2, 1] };

export function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}
