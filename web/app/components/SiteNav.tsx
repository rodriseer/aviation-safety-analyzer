"use client";

/** The bar across the top of every page. It sticks, and it follows the reader. */

import { useEffect, useRef, useState } from "react";

import { REPOSITORY_URL } from "@/lib/site";

import Logo from "./Logo";
import styles from "./SiteNav.module.css";

type Item = {
  anchor: string;
  /** Shown from 640px up, and the accessible name there. */
  full: string;
  /** Shown below 640px, and the accessible name there. */
  short: string;
};

/**
 * Both texts are in the DOM and CSS hides one with `display: none`, so the
 * accessible name is always the words on screen. WCAG's "label in name"
 * asks for that: a voice-control user says what they can see. A
 * visually-hidden copy would not do, because both would be read out.
 */
function labels(familyCount: number): Item[] {
  return [
    { anchor: "#problems", full: `The ${familyCount} problems`, short: "Problems" },
    { anchor: "#slides", full: "Escape slides", short: "Slides" },
    { anchor: "#aircraft", full: "Aircraft parts", short: "Parts" },
    { anchor: "#ai", full: "How the AI is checked", short: "AI check" },
    { anchor: "#method", full: "Method", short: "Method" },
  ];
}

export default function SiteNav({
  familyCount,
  away = false,
}: {
  familyCount: number;
  away?: boolean;
}) {
  const items = labels(familyCount);
  const section = (anchor: string) => (away ? `/${anchor}` : anchor);

  // Away from home there are no sections to watch, so the link back to the
  // list of problems is the current one and stays that way.
  const [current, setCurrent] = useState(away ? "#problems" : "");
  const [scrolls, setScrolls] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  // Which section is on screen. Without JavaScript this never runs and the
  // links still work; only the marker is missing.
  useEffect(() => {
    if (away) return;

    const anchors = items.map((item) => item.anchor);
    const sections = anchors
      .map((anchor) => document.querySelector(anchor))
      .filter((node): node is Element => node !== null);
    if (sections.length === 0) return;

    const onScreen = new Set<string>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const anchor = `#${entry.target.id}`;
          if (entry.isIntersecting) onScreen.add(anchor);
          else onScreen.delete(anchor);
        }
        // The highest section still on screen wins, so the marker moves down
        // the bar in the order the reader meets the sections.
        setCurrent(anchors.find((anchor) => onScreen.has(anchor)) ?? "");
      },
      // A band just under the bar: a section is current once its top clears
      // the bar and until it has mostly left upwards.
      { rootMargin: "-72px 0px -55% 0px" },
    );

    for (const node of sections) observer.observe(node);
    return () => observer.disconnect();
    // items is rebuilt each render from familyCount, so that is the real input.
  }, [away, familyCount]);

  // The row only scrolls sideways when it has to, and the hint only appears
  // when it does.
  useEffect(() => {
    const list = listRef.current;
    if (!list) return;

    const measure = () => setScrolls(list.scrollWidth > list.clientWidth + 1);
    measure();

    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  }, []);

  // Keep the current link in view when the row is scrolled. scrollLeft is set
  // directly rather than with scrollIntoView, which would move the page too.
  useEffect(() => {
    const list = listRef.current;
    if (!list || !scrolls || !current) return;

    const link = list.querySelector<HTMLAnchorElement>(`[data-anchor="${current}"]`);
    if (!link) return;

    const left = link.offsetLeft;
    const right = left + link.offsetWidth;
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const behavior = smooth ? "smooth" : "auto";

    if (left < list.scrollLeft) {
      list.scrollTo({ left: left - 12, behavior });
    } else if (right > list.scrollLeft + list.clientWidth) {
      list.scrollTo({ left: right - list.clientWidth + 12, behavior });
    }
  }, [current, scrolls]);

  return (
    <nav aria-label="Main" className={styles.bar}>
      <div className={`pageWidth ${styles.inner}`}>
        <a
          href={away ? "/" : "#top"}
          className={styles.wordmark}
          // Below 640px the word "SkyLens" is hidden and only the mark shows,
          // so the link needs a name of its own there.
          aria-label="SkyLens"
        >
          <Logo className={styles.logo} />
          <span className={styles.wordmarkText}>SkyLens</span>
        </a>

        <div className={styles.links} ref={listRef}>
          {items.map((item) => (
            <a
              key={item.anchor}
              href={section(item.anchor)}
              data-anchor={item.anchor}
              className={styles.link}
              aria-current={current === item.anchor ? "location" : undefined}
            >
              <span className={styles.full}>{item.full}</span>
              <span className={styles.short}>{item.short}</span>
            </a>
          ))}
          {/* On phones GitHub lives in the footer instead, where the same
              link already is. */}
          <a href={REPOSITORY_URL} className={`${styles.link} ${styles.repo}`}>
            GitHub
          </a>
        </div>

        {scrolls && (
          <span className={styles.hint} aria-hidden="true">
            &rsaquo;
          </span>
        )}
      </div>
    </nav>
  );
}
