"use client";

/**
 * Where in the flight: a side view of one flight, from parked to landing,
 * with each phase carrying its 2025 share.
 *
 * The path is the shape of a flight, not a scale: the height says which part
 * of the flight a phase belongs to, and the numbers say how common it is.
 * An aircraft slides to whichever phase the reader is pointing at.
 *
 * Drone operations and Other sit beside the path. Neither belongs on the
 * silhouette of an airliner's flight, and putting them there would invent a
 * place for them.
 *
 * The SVG holds the flight shape and the aircraft, which have to keep their
 * proportions. Every label and marker is HTML placed by percentage over the
 * same box, because text inside an SVG scales with the container: at full
 * width a 13px label would render at 24px.
 */

import { useState } from "react";

import type { Breakdown } from "@/lib/problems";

import ChartFrame, { ChartTooltip } from "./ChartFrame";
import type { TooltipAnchor } from "./ChartFrame";
import {
  EARLIER_YEAR,
  FEW_REPORTS,
  LATER_YEAR,
  countOf,
  formatShare,
  groupOf,
  notRecordedNote,
  yearOf,
} from "./chart-tools";
import frame from "./ChartFrame.module.css";
import styles from "./FlightPathChart.module.css";

const WIDTH = 640;
const HEIGHT = 230;

/**
 * Where each phase sits on the flight.
 *
 * Parked and Taxi are both on the ground, so both sit on the ground segment
 * rather than being merged: they are counted separately in the data, and
 * merging them here would change the numbers the chart reports.
 *
 * "above" puts a label over the path instead of under it, where the path is
 * too low for a label to fit beneath.
 */
const STOPS = [
  { name: "Parked", x: 30, y: 196, above: true },
  { name: "Taxi", x: 100, y: 196, above: true },
  { name: "Takeoff", x: 170, y: 190, above: true },
  { name: "Climb", x: 250, y: 120, above: true },
  { name: "Cruise", x: 360, y: 54, above: true },
  { name: "Descent", x: 450, y: 104, above: false },
  { name: "Approach", x: 530, y: 164, above: false },
  { name: "Landing", x: 605, y: 196, above: false },
] as const;

/** Phases listed beside the path rather than on it. */
const ASIDE = ["Drone operations", "Other"];

/** The flight itself, through the stops above. */
const FLIGHT_PATH =
  "M18 196 L150 196 " +
  "C178 196 196 170 214 148 " +
  "L300 80 " +
  "C320 64 336 54 360 54 " +
  "L400 54 " +
  "C430 54 444 80 462 110 " +
  "L516 176 " +
  "C526 190 540 196 560 196 " +
  "L622 196";

/** A small airliner seen from the side, nose to the right. */
function Aircraft() {
  return (
    <g className={styles.aircraft}>
      <path d="M-11 0 L4 0 L11 -1 L11 1 L4 0 Z" />
      <path d="M-2 0 L-7 -7 L-3 -7 L2 0 Z" />
      <path d="M-2 0 L-7 7 L-3 7 L2 0 Z" />
      <path d="M-10 0 L-13 -5 L-10 -5 L-8 0 Z" />
    </g>
  );
}

export default function FlightPathChart({
  phases,
  plainName,
}: {
  phases: Breakdown;
  plainName: string;
}) {
  const [active, setActive] = useState<string | null>(null);

  const earlier = yearOf(phases.years, EARLIER_YEAR);
  const later = yearOf(phases.years, LATER_YEAR);

  const figuresFor = (name: string) => {
    const a = groupOf(earlier, name);
    const b = groupOf(later, name);
    return {
      a,
      b,
      /* Under ten reports in either year is too few to read anything into,
         and a share built on three reports looks as solid as one built on
         three hundred unless the chart says otherwise. */
      few: a.reports < FEW_REPORTS || b.reports < FEW_REPORTS,
    };
  };

  const linesFor = (name: string) => {
    const { a, b, few } = figuresFor(name);
    return [
      name,
      `${LATER_YEAR}: ${countOf(b.reports, b.counted)} (${formatShare(b.share)}%)`,
      `${EARLIER_YEAR}: ${countOf(a.reports, a.counted)} (${formatShare(a.share)}%)`,
      ...(few ? ["Few reports: treat with care"] : []),
    ];
  };

  const activeStop = STOPS.find((stop) => stop.name === active);
  // Parked when nothing is picked: the flight has not started.
  const parked = STOPS[0];
  const aircraftAt = activeStop ?? parked;

  const anchor: TooltipAnchor | null = active
    ? {
        x: ((activeStop?.x ?? 40) / WIDTH) * 100,
        y: (((activeStop?.y ?? 40) - 26) / HEIGHT) * 100,
        lines: linesFor(active),
      }
    : null;

  const busiest = [...STOPS]
    .map((stop) => ({ name: stop.name, share: groupOf(later, stop.name).share }))
    .sort((one, other) => other.share - one.share)[0];

  return (
    <ChartFrame
      heading="Where in the flight"
      caption={`The share of ${plainName.toLowerCase()} reports naming each part of the flight in ${LATER_YEAR}. The most common is ${busiest.name.toLowerCase()}, at ${formatShare(busiest.share)}%. Point at a phase for both years.`}
      note={notRecordedNote(phases.years, "a flight phase")}
    >
      {/* canvas scrolls sideways on a phone; track is what scrolls. The
          buttons and the tooltip are placed in percentages of the track, so
          they stay over their marks however far it has been scrolled. */}
      <div className={styles.canvas}>
        <div className={styles.track}>
        {/* The drawing is decoration: the caption says what it shows, and
            each phase's button carries its figures. */}
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className={styles.svg}
          data-draw-sweep=""
          aria-hidden="true"
        >
          <line x1="0" x2={WIDTH} y1="210" y2="210" className={styles.ground} />

          <path d={FLIGHT_PATH} className={styles.flightPath} />

          {/* Slides to the phase being pointed at; parked when none is. */}
          <g
            data-glide=""
            transform={`translate(${aircraftAt.x} ${aircraftAt.y})`}
          >
            <Aircraft />
          </g>
        </svg>

        {STOPS.map((stop) => {
          const { b, few } = figuresFor(stop.name);
          const on = active === stop.name;
          return (
            <span
              key={stop.name}
              // The marker and its figures appear together, as the sweep
              // reaches this phase.
              data-draw-point=""
              className={styles.label}
              style={{
                left: `${(stop.x / WIDTH) * 100}%`,
                top: `${(stop.y / HEIGHT) * 100}%`,
                transitionDelay: `${Math.round((stop.x / WIDTH) * 800)}ms`,
              }}
              aria-hidden="true"
            >
              <span
                className={`${styles.stop} ${few ? styles.stopFew : ""} ${
                  on ? styles.stopOn : ""
                }`}
              />
              <span
                className={stop.above ? styles.textAbove : styles.textBelow}
              >
                <span className={styles.stopName}>{stop.name}</span>
                <span className={styles.stopShare}>
                  {formatShare(b.share)}%
                </span>
                {few && <span className={styles.fewMark}>few reports</span>}
              </span>
            </span>
          );
        })}

        {/* A real button over each phase: focusable, announced on its own,
            and a 44px touch target, which an SVG <g tabindex> is not. */}
        {STOPS.map((stop) => (
          <button
            key={stop.name}
            type="button"
            className={`${frame.hit} ${styles.hit}`}
            style={{
              left: `${(stop.x / WIDTH) * 100}%`,
              top: `${(stop.y / HEIGHT) * 100}%`,
            }}
            aria-label={linesFor(stop.name).join(". ")}
            onMouseEnter={() => setActive(stop.name)}
            onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(stop.name)}
            onBlur={() => setActive(null)}
            onClick={() => setActive(stop.name)}
          />
        ))}

        <ChartTooltip anchor={anchor} />
        </div>
      </div>

      <ul className={styles.aside}>
        {ASIDE.map((name) => {
          const { a, b, few } = figuresFor(name);
          return (
            <li key={name} className={styles.asideRow}>
              <span className={styles.asideName}>
                {name}
                {few && <span className={styles.few}> few reports</span>}
              </span>
              <span className={styles.asideFigures}>
                {formatShare(b.share)}% in {LATER_YEAR} ({countOf(b.reports, b.counted)}),{" "}
                {formatShare(a.share)}% in {EARLIER_YEAR}
              </span>
            </li>
          );
        })}
      </ul>
    </ChartFrame>
  );
}
