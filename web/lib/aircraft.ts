/**
 * The ten aircraft parts behind the exploded drawing on the home page.
 *
 * Read at build time, like every other file in web/data. The shares here are
 * of reports that named a part, not of all reports: ASRS's component columns
 * are filled in more often in 2025 than 2024, and dividing by all reports
 * would turn that rise in paperwork into a rise in every part. Both
 * denominators travel with each year so a page can state them.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";

export type PartValue = { value: string; reports: number };

export type PartProblem = {
  family: string;
  plainName: string;
  slug: string;
  reports: number;
  share: number;
};

/** NASA's own one-line summary of a report. Their words, not this project's. */
export type PartExample = { acn: number; synopsis: string };

export type PartYear = {
  year: number;
  reports: number;
  /** Reports that named any part that year: what the share is out of. */
  namedAPart: number;
  /** Every report that year, named a part or not. */
  allReports: number;
  share: number;
  /** The 95% Wilson interval, as [low, high]. */
  range: [number, number];
  topValues: PartValue[];
};

export type AircraftPart = {
  name: string;
  slug: string;
  years: PartYear[];
  changePoints: number;
  pValue: number;
  significant: boolean;
  problems: PartProblem[];
  examples: PartExample[];
};

export type Aircraft = {
  note: string;
  /** 0.05 shared out between the parts (the Bonferroni correction). */
  threshold: number;
  parts: AircraftPart[];
};

type RawYear = {
  year: number;
  reports: number;
  named_a_part: number;
  all_reports: number;
  share: number;
  ci_low: number;
  ci_high: number;
  top_values: PartValue[];
};

type RawPart = {
  part: string;
  slug: string;
  years: RawYear[];
  change_points: number;
  p_value: number;
  significant: boolean;
  problems: {
    family: string;
    plain_name: string;
    slug: string;
    reports: number;
    share: number;
  }[];
  examples: PartExample[];
};

type RawAircraft = {
  note: string;
  significance_threshold: number;
  order: string[];
  parts: RawPart[];
};

function readAircraft(): RawAircraft {
  const path = join(process.cwd(), "data", "aircraft_parts.json");
  return JSON.parse(readFileSync(path, "utf8")) as RawAircraft;
}

export function getAircraft(): Aircraft {
  const raw = readAircraft();
  return {
    note: raw.note,
    threshold: raw.significance_threshold,
    parts: raw.parts.map((part) => ({
      name: part.part,
      slug: part.slug,
      changePoints: part.change_points,
      pValue: part.p_value,
      significant: part.significant,
      problems: part.problems.map((problem) => ({
        family: problem.family,
        plainName: problem.plain_name,
        slug: problem.slug,
        reports: problem.reports,
        share: problem.share,
      })),
      examples: part.examples,
      years: part.years.map((year) => ({
        year: year.year,
        reports: year.reports,
        namedAPart: year.named_a_part,
        allReports: year.all_reports,
        share: year.share,
        range: [year.ci_low, year.ci_high],
        topValues: year.top_values,
      })),
    })),
  };
}
