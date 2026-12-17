/**
 * The dark band at the top of every page: the navigation, the hero with its
 * alert display, and the strip explaining where a report comes from.
 */

import type { AlertRow } from "@/lib/alerts";

import Hero from "./Hero";
import ReportPath from "./ReportPath";
import SiteNav from "./SiteNav";
import styles from "./SiteHeader.module.css";

type Props = {
  totalReports: number;
  familyCount: number;
  alertRows: AlertRow[];
  comparedYears: number[];
};

export default function SiteHeader({
  totalReports,
  familyCount,
  alertRows,
  comparedYears,
}: Props) {
  return (
    <header className={`onDark ${styles.header}`}>
      <div className="pageWidth">
        <SiteNav familyCount={familyCount} />
        <Hero
          totalReports={totalReports}
          familyCount={familyCount}
          alertRows={alertRows}
          comparedYears={comparedYears}
        />
        <ReportPath />
      </div>
    </header>
  );
}
