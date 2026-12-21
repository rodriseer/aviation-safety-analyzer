/**
 * "How a report gets here": the four steps a safety report travels before
 * Avertiq counts it.
 *
 * The numbers are kept because the order matters — a reader needs to know
 * that NASA's analysts tag a report after the reporter has written it, which
 * is what the rest of the site rests on.
 */

import ProductName from "./ProductName";
import styles from "./ReportPath.module.css";

const STEPS = [
  "A pilot, controller, mechanic or flight attendant sees something go wrong.",
  "They send NASA a confidential report, in their own words.",
  "NASA analysts tag what kind of problem it was.",
  // The last step names the product, so it is a fragment rather than a string.
  <>
    <ProductName /> counts the tags, reads the stories and pulls out the fixes.
  </>,
];

export default function ReportPath() {
  return (
    <div className={styles.strip}>
      <h2 className={styles.heading}>How a report gets here</h2>
      <ol className={styles.steps}>
        {STEPS.map((step, index) => (
          <li key={index}>
            <span className={styles.number}>{index + 1} </span>
            {step}
          </li>
        ))}
      </ol>
    </div>
  );
}
