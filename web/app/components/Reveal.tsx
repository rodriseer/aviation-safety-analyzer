"use client";

/**
 * Fades a section in and lifts it 8px the first time it scrolls into view.
 *
 * It runs once: the observer stops watching as soon as the section has
 * appeared, so nothing replays when the reader scrolls back up.
 *
 * The hidden state lives in globals.css on [data-reveal], which also holds
 * the reduced-motion rule. layout.tsx carries a <noscript> rule that forces
 * every section visible, so a reader without JavaScript sees the page rather
 * than a blank one.
 */

import { useEffect, useRef, useState } from "react";

/** How much of a section has to be on screen before it appears. */
const VISIBLE_FRACTION = 0.1;

export default function Reveal({
  children,
  as: Element = "div",
}: {
  children: React.ReactNode;
  as?: "div" | "section";
}) {
  const ref = useRef<HTMLElement | null>(null);
  const [revealed, setRevealed] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    // A browser without IntersectionObserver, or a section already on screen
    // before the observer starts, must still end up visible.
    if (typeof IntersectionObserver === "undefined") {
      setRevealed(true);
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setRevealed(true);
          observer.disconnect();
        }
      },
      { threshold: VISIBLE_FRACTION },
    );

    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return (
    <Element
      ref={ref as React.Ref<HTMLDivElement & HTMLElement>}
      data-reveal=""
      data-revealed={revealed ? "true" : "false"}
    >
      {children}
    </Element>
  );
}
