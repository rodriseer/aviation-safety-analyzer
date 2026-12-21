/**
 * The top of the home page: what Avertiq is, in one headline and one
 * paragraph, with the alert display beside it.
 */

import type { AlertRow } from "@/lib/alerts";
import { formatCount } from "@/lib/site-data";

import AlertDisplay from "./AlertDisplay";
import ProductName from "./ProductName";
import styles from "./Hero.module.css";

type Props = {
  totalReports: number;
  familyCount: number;
  alertRows: AlertRow[];
  comparedYears: number[];
};

export default function Hero({
  totalReports,
  familyCount,
  alertRows,
  comparedYears,
}: Props) {
  return (
    <div className={styles.hero}>
      <div className={styles.copy}>
        <h1 className={styles.headline}>
          What goes wrong in aviation, and what would help
        </h1>
        <p className={styles.standfirst}>
          <ProductName /> reads {formatCount(totalReports)} safety reports that
          pilots,
          controllers, mechanics and cabin crews sent to NASA. It explains{" "}
          {familyCount} kinds of problems, shows which grew in{" "}
          {comparedYears[1]}, and lists what the reporters said would prevent
          them.
        </p>
        <a href="#problems" className={styles.cta}>
          Explore the {familyCount} problems
        </a>
        {/* The site uses NASA's own colours and reads NASA's data, so it says
            plainly near the top that it is nobody's but its author's. */}
        <p className={styles.independence}>
          An independent project. Not affiliated with NASA.
        </p>
      </div>

      <AlertDisplay rows={alertRows} comparedYears={comparedYears} />
    </div>
  );
}
