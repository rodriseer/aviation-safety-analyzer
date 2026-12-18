"use client";

/**
 * Fades a section in and lifts it 8px the first time it scrolls into view.
 *
 * The hidden state lives in globals.css on [data-reveal], which also holds
 * the reduced-motion rule and the rules for charts that draw themselves.
 * layout.tsx carries a <noscript> rule that forces every section visible, so
 * a reader without JavaScript sees the page rather than a blank one.
 */

import useInView from "./useInView";

export default function Reveal({
  children,
  as: Element = "div",
}: {
  children: React.ReactNode;
  as?: "div" | "section";
}) {
  const { ref, inView } = useInView<HTMLDivElement>();

  return (
    <Element
      ref={ref as React.Ref<HTMLDivElement & HTMLElement>}
      data-reveal=""
      data-revealed={inView ? "true" : "false"}
    >
      {children}
    </Element>
  );
}
