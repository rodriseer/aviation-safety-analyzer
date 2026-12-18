"use client";

/**
 * The aircraft on the home page, in ten pieces.
 *
 * It comes apart once when it scrolls into view, and a button puts it back
 * together. Each piece is a real button that opens a panel of what its
 * reports say.
 *
 * Only a part whose change beat chance is amber. Every other piece stays
 * ink, and the labels carry the 2025 share and no change figure: nine of the
 * ten parts fell slightly, but only because they share one pool with doors,
 * and a minus sign beside each would read as nine improvements.
 */

import { useMemo, useState } from "react";

import type { Aircraft, AircraftPart } from "@/lib/aircraft";

import useInView from "../useInView";
import AircraftPanel from "./AircraftPanel";
import {
  PIECES,
  VIEW_HEIGHT,
  VIEW_WIDTH,
} from "./aircraft-shapes";
import styles from "./ExplodedAircraft.module.css";

/** The part that is listed beside the drawing rather than drawn on it. */
const BESIDE_THE_DRAWING = "Other or unknown";

const LATER_YEAR = 2025;

function formatShare(value: number): string {
  return value.toFixed(1);
}

function percent(value: number, total: number): string {
  return `${(value / total) * 100}%`;
}

export default function ExplodedAircraft({ aircraft }: { aircraft: Aircraft }) {
  const { ref, inView } = useInView<HTMLDivElement>();

  // null until the reader presses the button: before that the drawing
  // follows the page, coming apart as it arrives.
  const [choice, setChoice] = useState<"apart" | "together" | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const apart = choice === null ? inView : choice === "apart";

  const byName = useMemo(
    () => new Map(aircraft.parts.map((part) => [part.name, part])),
    [aircraft.parts],
  );

  const selectedPart: AircraftPart | null =
    aircraft.parts.find((part) => part.slug === selected) ?? null;

  const aside = byName.get(BESIDE_THE_DRAWING);

  const shareOf = (part: AircraftPart | undefined) =>
    part?.years.find((year) => year.year === LATER_YEAR)?.share ?? 0;

  return (
    <section id="aircraft" className={`pageWidth ${styles.section}`}>
      <div className={styles.head}>
        <div>
          <h2 className={styles.heading}>Which part of the aircraft</h2>
          <p className={styles.standfirst}>
            Reporters name the part involved on about four reports in ten.
            Take the aircraft apart to see how often each one comes up, and
            pick a part to read what went wrong with it.
          </p>
        </div>
        <button
          type="button"
          className={styles.toggle}
          aria-pressed={apart}
          onClick={() => setChoice(apart ? "together" : "apart")}
        >
          {apart ? "Assemble" : "Take apart"}
        </button>
      </div>

      <div className={styles.layout}>
        <div ref={ref} className={styles.stage} data-apart={apart ? "true" : "false"}>
          {/* On a narrow screen the drawing keeps its size and the box
              scrolls sideways. Nine labelled parts shrunk to 390px are
              unreadable, and the buttons are positioned against this track
              so they stay on their parts as it scrolls. */}
          <div className={styles.track}>
          {/* The drawing is decoration. Every figure on it is repeated by the
              buttons over it, which carry the accessible names. */}
          <svg
            viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
            className={styles.svg}
            aria-hidden="true"
          >
            {/* A thread from where each part sits now back to where it
                belongs. Without them the parts read as scattered pieces
                rather than as one aircraft taken apart. They converge on
                the fuselage, which is where it came from, so no ghost
                outline is needed: drawing one put a second fuselage on the
                page competing with the real structure piece. */}
            {PIECES.map((piece) => (
              <line
                key={`leader-${piece.name}`}
                data-part-leader=""
                className={styles.leader}
                x1={piece.anchor[0]}
                y1={piece.anchor[1]}
                x2={piece.anchor[0] + piece.offset[0]}
                y2={piece.anchor[1] + piece.offset[1]}
              />
            ))}

            {PIECES.map((piece) => {
              const part = byName.get(piece.name);
              const changed = part?.significant ?? false;
              const on = part ? part.slug === selected : false;

              return (
                <g
                  key={piece.name}
                  data-piece=""
                  style={
                    {
                      "--dx": `${piece.offset[0]}px`,
                      "--dy": `${piece.offset[1]}px`,
                    } as React.CSSProperties
                  }
                >
                  {piece.draw(
                    `${styles.piece} ${changed ? styles.pieceChanged : ""} ${
                      on ? styles.pieceOn : ""
                    }`,
                  )}
                </g>
              );
            })}
          </svg>

          {PIECES.map((piece) => {
            const part = byName.get(piece.name);
            if (!part) return null;

            const [x, y] = piece.anchor;
            const [width, height] = piece.hit;
            const left = x + (apart ? piece.offset[0] : 0);
            const top = y + (apart ? piece.offset[1] : 0);
            const changed = part.significant;

            return (
              <button
                key={piece.name}
                type="button"
                className={`${styles.hit} ${
                  part.slug === selected ? styles.hitOn : ""
                }`}
                style={{
                  left: percent(left, VIEW_WIDTH),
                  top: percent(top, VIEW_HEIGHT),
                  width: percent(width, VIEW_WIDTH),
                  height: percent(height, VIEW_HEIGHT),
                }}
                aria-pressed={part.slug === selected}
                aria-label={`${part.name}. ${formatShare(
                  shareOf(part),
                )}% of ${LATER_YEAR} reports that named a part.`}
                onClick={() =>
                  setSelected(part.slug === selected ? null : part.slug)
                }
              >
                <span
                  data-part-label=""
                  className={`${styles.label} ${
                    piece.labelAbove ? styles.labelAbove : styles.labelBelow
                  } ${changed ? styles.labelChanged : ""}`}
                >
                  <span className={styles.labelName}>{piece.short}</span>
                  <span className={styles.labelShare}>
                    {formatShare(shareOf(part))}%
                  </span>
                </span>
              </button>
            );
          })}
          </div>
        </div>

        <AircraftPanel part={selectedPart} threshold={aircraft.threshold} />
      </div>

      {aside && (
        <div className={styles.aside}>
          <button
            type="button"
            className={`${styles.asideRow} ${
              aside.slug === selected ? styles.asideOn : ""
            }`}
            aria-pressed={aside.slug === selected}
            onClick={() =>
              setSelected(aside.slug === selected ? null : aside.slug)
            }
          >
            <span className={styles.asideName}>{aside.name}</span>
            <span className={styles.asideNote}>
              not on the drawing: mostly the value &ldquo;Unknown&rdquo;, and
              drone parts
            </span>
            <span className={styles.asideShare}>
              {formatShare(shareOf(aside))}%
            </span>
          </button>
        </div>
      )}

      <p className={styles.note}>{aircraft.note}</p>
      <p className={styles.note}>
        The ten parts share one pool, so when doors grew the rest took a
        smaller slice of it and their shares slipped a little. None of those
        falls is bigger than chance, and none of them means a part got better.
      </p>
    </section>
  );
}
