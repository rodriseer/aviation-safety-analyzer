/**
 * A tiny two-line chart of one problem's monthly share, 2024 against 2025.
 *
 * Rendered on the server as plain SVG: it carries no state and no handlers,
 * so the home page ships no JavaScript for it and no monthly data.
 */

import type { MonthShare } from "@/lib/problems";

import styles from "./Sparkline.module.css";

const WIDTH = 64;
const HEIGHT = 20;
/** Keeps the stroke from being clipped at the top and bottom edges. */
const PADDING = 2;

function pointsFor(months: MonthShare[], highest: number): string {
  const steps = months.length - 1;
  return months
    .map((month, index) => {
      const x = steps === 0 ? 0 : (index / steps) * WIDTH;
      const usable = HEIGHT - PADDING * 2;
      const y = HEIGHT - PADDING - (month.share / highest) * usable;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export default function Sparkline({
  monthly,
  plainName,
}: {
  monthly: MonthShare[];
  plainName: string;
}) {
  const years = [...new Set(monthly.map((month) => month.year))].sort();
  const [earlier, later] = years;

  const byYear = (year: number) =>
    monthly.filter((month) => month.year === year).sort((a, b) => a.month - b.month);

  // Both lines share one scale, or the two years could not be compared.
  // A flat-zero problem would divide by zero, so the floor is 1.
  const highest = Math.max(...monthly.map((month) => month.share), 1);

  return (
    <svg
      className={styles.sparkline}
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      width={WIDTH}
      height={HEIGHT}
      role="img"
      aria-label={`${plainName}: its share of reports month by month, ${earlier} and ${later}`}
    >
      <polyline
        className={styles.earlier}
        points={pointsFor(byYear(earlier), highest)}
      />
      <polyline
        className={styles.later}
        points={pointsFor(byYear(later), highest)}
      />
    </svg>
  );
}
