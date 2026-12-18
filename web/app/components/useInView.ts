"use client";

/**
 * Tells a component when it has first scrolled into view, and then stops
 * watching.
 *
 * Everything on this site that animates runs once, so this never flips back
 * to false: a reader scrolling up past a chart does not set it off again.
 *
 * Reveal uses it for the section fade, and the exploded aircraft uses it to
 * come apart. Both need the same answer, so they ask the same question.
 */

import { useEffect, useRef, useState } from "react";

/** How much of the element has to be on screen before it counts as seen. */
const VISIBLE_FRACTION = 0.1;

export default function useInView<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [inView, setInView] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    // A browser without IntersectionObserver must still end up showing the
    // finished state rather than nothing.
    if (typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setInView(true);
          observer.disconnect();
        }
      },
      { threshold: VISIBLE_FRACTION },
    );

    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return { ref, inView };
}
