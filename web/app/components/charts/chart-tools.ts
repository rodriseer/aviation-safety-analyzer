/**
 * Small pieces the three problem charts share.
 *
 * Nothing here draws anything. It is the arithmetic and the wording that all
 * three need, kept in one place so a share is formatted the same way on
 * every chart and a reader meets one voice.
 */

import type { BreakdownYear } from "@/lib/problems";

/** January to September: the months every year of the study covers. */
export const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9] as const;

/** The two years Avertiq compares. */
export const EARLIER_YEAR = 2024;
export const LATER_YEAR = 2025;

/**
 * Under this many reports in a year, a group is too small to read anything
 * into, and the chart says so rather than letting the reader guess.
 */
export const FEW_REPORTS = 10;

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export function monthName(month: number): string {
  return MONTH_NAMES[month - 1];
}

export function shortMonthName(month: number): string {
  return monthName(month).slice(0, 3);
}

/** One decimal, the way every share on the site is written. */
export function formatShare(value: number): string {
  return value.toFixed(1);
}

/** Thousands separated, as DESIGN.md's copy rules ask. */
export function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

/**
 * "14 of 175 reports" — DESIGN.md asks for every number with its total, so
 * no share is ever shown on its own.
 */
export function countOf(reports: number, total: number): string {
  return `${formatCount(reports)} of ${formatCount(total)} reports`;
}

/**
 * A round number at or above the largest value, for the top of a scale.
 *
 * Charts drawn to their exact maximum put a point hard against the top edge
 * and give the axis an unreadable label like 6.11%. This rounds up to a 1, 2
 * or 5 step instead.
 */
export function niceMax(values: number[]): number {
  const highest = Math.max(...values, 0);
  if (highest <= 0) return 1;

  // A close ladder of steps. A coarse one (1, 2, 5, 10) turns a peak of
  // 6.1% into a scale that tops out at 10% and wastes half the chart.
  const power = 10 ** Math.floor(Math.log10(highest));
  for (const step of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) {
    const candidate = step * power;
    if (candidate >= highest) return candidate;
  }
  return 10 * power;
}

/** The year a breakdown holds, or undefined if the export left it out. */
export function yearOf(
  years: BreakdownYear[],
  year: number,
): BreakdownYear | undefined {
  return years.find((entry) => entry.year === year);
}

/** A group's figures for one year, zeroed if that group is absent. */
export function groupOf(year: BreakdownYear | undefined, name: string) {
  const found = year?.groups.find((group) => group.name === name);
  return {
    reports: found?.reports ?? 0,
    share: found?.share ?? 0,
    counted: year?.reportsCounted ?? 0,
  };
}

/**
 * The sentence under a phase or role chart: how many reports recorded
 * nothing, and why the shares can pass 100%.
 *
 * Both facts come from the data rather than being asserted: a report can
 * name several phases and several roles, so it is counted once in each group
 * it names.
 */
export function notRecordedNote(
  years: BreakdownYear[],
  thing: string,
): string {
  const parts = years
    .filter((year) => year.notRecorded > 0)
    .map((year) => `${formatCount(year.notRecorded)} in ${year.year}`);

  const missing =
    parts.length > 0
      ? `${parts.join(" and ")} ${
          parts.length === 1 ? "report" : "reports"
        } didn’t record ${thing}, and ${
          parts.length === 1 ? "is" : "are"
        } left out of these shares. `
      : `Every report recorded ${thing}. `;

  return (
    missing +
    `A report can name more than one, so the shares add up to more than 100%.`
  );
}
