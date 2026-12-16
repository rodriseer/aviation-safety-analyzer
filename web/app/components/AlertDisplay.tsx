/**
 * The alert display: the one piece of the site that looks like a cockpit
 * instrument. DESIGN.md allows B612 and uppercase text inside this component
 * and nowhere else.
 *
 * It takes its rows already worked out by lib/alerts.ts, so this file only
 * decides how they look.
 */

import type { AlertRow } from "@/lib/alerts";

import styles from "./AlertDisplay.module.css";

type Props = {
  rows: AlertRow[];
  /** The two years being compared, e.g. [2024, 2025]. */
  comparedYears: number[];
};

export default function AlertDisplay({ rows, comparedYears }: Props) {
  const [from, to] = comparedYears;

  return (
    <figure className={styles.figure}>
      <div className={styles.bezel}>
        <div className={styles.screen}>
          <div className={styles.screenHeading}>
            <span>Alerts</span>
            <span>
              {from} &rarr; {to}
            </span>
          </div>

          <ul className={styles.rows}>
            {rows.map((row) => {
              const className = [
                styles.row,
                row.tone === "attention" ? styles.attention : styles.information,
                row.startsNewGroup ? styles.newGroup : "",
              ]
                .filter(Boolean)
                .join(" ");

              return (
                <li key={row.label} className={className}>
                  {row.href ? (
                    <a href={row.href} className={styles.rowInner}>
                      <span>{row.label}</span>
                      <span>{row.value}</span>
                    </a>
                  ) : (
                    <div className={styles.rowInner}>
                      <span>{row.label}</span>
                      <span>{row.value}</span>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </div>

      <figcaption className={styles.caption}>
        Sorted the way a cockpit alert screen sorts messages: amber needs
        attention, white is for information.
      </figcaption>
    </figure>
  );
}
