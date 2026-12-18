/**
 * One FAA diagram per aircraft part, for the panel beside the parts list.
 *
 * Every figure here was drawn by the FAA itself. The 2023 handbooks print
 * almost no per-figure credits, so each pick was checked three ways: no
 * credit line or copyright notice on the figure, no manufacturer in the
 * drawing, and no chapter-level acknowledgment that could cover it. The
 * full record, with handbook, edition, chapter, page and source URL, is in
 * reference/faa_figures.csv.
 *
 * Doors and escape slides has no entry: none of the three handbooks draws a
 * cabin door or an escape slide, and a landing gear door would mislead. A
 * part with no figure shows no figure, not an empty box.
 *
 * The images are exported by src/export_faa_figures.py
 * at twice the size they are shown at, so they stay sharp.
 * width and height are the file's real pixel size: the browser uses them to
 * keep the right amount of room while the image loads, so the panel does
 * not jump.
 */

/** A handbook, written the way the caption says it. */
type Handbook = {
  title: string;
  document: string;
  url: string;
};

const PHAK: Handbook = {
  title: "Pilot’s Handbook of Aeronautical Knowledge",
  document: "FAA-H-8083-25C",
  url: "https://www.faa.gov/regulations_policies/handbooks_manuals/aviation/faa-h-8083-25c.pdf",
};

const AIRFRAME: Handbook = {
  title: "Aviation Maintenance Technician Handbook—Airframe",
  document: "FAA-H-8083-31B",
  url: "https://www.faa.gov/regulations_policies/handbooks_manuals/aviation/FAA-H-8083-31B_Aviation_Maintenance_Technician_Handbook.pdf",
};

export type FaaFigure = {
  /** Served from web/public, so the path starts at the site root. */
  src: string;
  width: number;
  height: number;
  figure: string;
  handbook: Handbook;
  /** What the drawing shows, for a reader who cannot see it. */
  alt: string;
};

/** Keyed by the part's slug in aircraft_parts.json. */
const FIGURES: Record<string, FaaFigure> = {
  "landing-gear-wheels-and-brakes": {
    src: "/images/faa/landing-gear.png",
    width: 628,
    height: 679,
    figure: "Figure 13-10",
    handbook: AIRFRAME,
    alt: "A cutaway drawing of a main landing gear bogie truck, labelling the shock strut, torsion links, drag and side struts, the uplock and downlock actuators, the axle and the wheel.",
  },
  "engines-and-thrust": {
    src: "/images/faa/engines.png",
    width: 699,
    height: 205,
    figure: "Figure 7-25",
    handbook: PHAK,
    alt: "A cutaway drawing of a turbofan engine, labelling the inlet, duct fan, compressor, combustion chamber, fuel injector, turbine and nozzle, with arrows tracing the primary and secondary air streams from front to back.",
  },
  "wings-and-flight-controls": {
    src: "/images/faa/wings.png",
    width: 337,
    height: 679,
    figure: "Figure 6-17",
    handbook: PHAK,
    alt: "Six side-on drawings of a wing section: a basic section, then plain, split, slotted, Fowler and slotted Fowler flaps, each shown lowered, with arrows showing the air flowing over and through them.",
  },
  "cockpit-instruments-and-avionics": {
    src: "/images/faa/cockpit-instruments.png",
    width: 704,
    height: 429,
    figure: "Figure 8-1",
    handbook: PHAK,
    alt: "A drawing of an aircraft’s pitot-static system: the pitot tube, its drain hole and heaters, the static port and an alternate static source, joined by lines to the airspeed indicator, vertical speed indicator and altimeter.",
  },
  "electrical-system": {
    src: "/images/faa/electrical.png",
    width: 604,
    height: 683,
    figure: "Figure 7-34",
    handbook: PHAK,
    alt: "A schematic of a light aircraft’s electrical system: battery, alternator, master switch, ammeter and starter feeding a primary bus and an avionics bus, with every circuit breaker labelled by what it supplies, from landing lights to the radios.",
  },
  "fuel-and-hydraulic-systems": {
    src: "/images/faa/fuel.png",
    width: 703,
    height: 669,
    figure: "Figure 14-16",
    handbook: AIRFRAME,
    alt: "A schematic of a low-wing twin-engine aircraft’s fuel system: left and right main and auxiliary tanks, their selector valves, fuel pumps, strainers and vapour separators, and the lines running from each side to its engine’s fuel manifold.",
  },
  "cabin-cargo-and-pressurization": {
    src: "/images/faa/pressurization.png",
    width: 458,
    height: 682,
    figure: "Figure 7-40",
    handbook: PHAK,
    alt: "A cutaway drawing through a pressurised cabin, labelling the air scoops, heat exchanger, turbocharger compressor section, floor level outlets, the outflow valve and the safety dump valve, with air at each stage colour-coded.",
  },
  "airframe-and-structure": {
    src: "/images/faa/airframe-structure.png",
    width: 701,
    height: 634,
    figure: "Figure 1-17",
    handbook: AIRFRAME,
    alt: "A cutaway drawing of a semimonocoque fuselage, with the outer skin peeled back to show the bulkheads, the longerons running along the length and the lighter stringers between them.",
  },
};

/** The figure for a part, or null where the FAA has no suitable drawing. */
export function figureForPart(slug: string): FaaFigure | null {
  return FIGURES[slug] ?? null;
}

/** "Figure 7-25, Pilot’s Handbook of Aeronautical Knowledge (FAA-H-8083-25C), FAA" */
export function captionFor(figure: FaaFigure): string {
  return `${figure.figure}, ${figure.handbook.title} (${figure.handbook.document}), FAA`;
}
