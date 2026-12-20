/**
 * The home page: what SkyLens is, and the 14 problems to open.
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
      <SiteHeader
        totalReports={summary.total_reports}
        familyCount={families.length}
        alertRows={buildAlertRows(families, slides)}
        comparedYears={summary.study_window.compared_years}
      />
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
      <SiteFooter
        studyMonths={formatStudyMonths(summary)}
        studyYears={formatStudyYears(summary)}
      />
    </div>
  );
}
