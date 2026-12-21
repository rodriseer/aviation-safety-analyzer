/**
 * The home page: what Avertiq is, and the 14 problems to open.
 *
 * A server component. The reads below happen while the site is being built
 * and never in a visitor's browser.
 */

import PartsRanking from "./components/aircraft/PartsRanking";
import AiCheck from "./components/AiCheck";
import EscapeSlides from "./components/EscapeSlides";
import Method from "./components/Method";
import ProblemList from "./components/ProblemList";
import Reveal from "./components/Reveal";
import SiteFooter from "./components/SiteFooter";
import SiteHeader from "./components/SiteHeader";
import SiteNav from "./components/SiteNav";
import { getAircraft } from "@/lib/aircraft";
import { buildAlertRows } from "@/lib/alerts";
import { getProblemSummaries } from "@/lib/problems";
import {
  formatStudyMonths,
  formatStudyYears,
  getAiCheck,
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
      {/* A direct child of the page, not of the header: a sticky element only
          sticks for as long as its own parent is on screen. */}
      <SiteNav familyCount={families.length} />
      <SiteHeader
        totalReports={summary.total_reports}
        familyCount={families.length}
        alertRows={buildAlertRows(families, slides)}
        comparedYears={summary.study_window.compared_years}
      />
      <main id="main">
        <Reveal>
          <ProblemList problems={getProblemSummaries()} />
        </Reveal>
        <Reveal>
          <EscapeSlides slides={slides} />
        </Reveal>
        <PartsRanking aircraft={getAircraft()} />
        <Reveal>
          <AiCheck check={getAiCheck()} />
        </Reveal>
        <Reveal>
          <Method summary={summary} />
        </Reveal>
      </main>
      <SiteFooter
        studyMonths={formatStudyMonths(summary)}
        studyYears={formatStudyYears(summary)}
      />
    </div>
  );
}
