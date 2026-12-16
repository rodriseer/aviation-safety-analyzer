/**
 * The home page.
 *
 * This is a server component, so the three reads below happen while the site
 * is being built and never in a visitor's browser. The finished page is
 * plain HTML.
 */

import SiteFooter from "./components/SiteFooter";
import SiteHeader from "./components/SiteHeader";
import { buildAlertRows } from "@/lib/alerts";
import {
  formatStudyMonths,
  formatStudyYears,
  getEscapeSlides,
  getFamilies,
  getSiteSummary,
} from "@/lib/site-data";

export default function HomePage() {
  const families = getFamilies();
  const slides = getEscapeSlides();
  const summary = getSiteSummary();

  return (
    <div id="top">
      <SiteHeader
        totalReports={summary.total_reports}
        familyCount={families.length}
        alertRows={buildAlertRows(families, slides)}
        comparedYears={summary.study_window.compared_years}
      />
      <SiteFooter
        studyMonths={formatStudyMonths(summary)}
        studyYears={formatStudyYears(summary)}
      />
    </div>
  );
}
