"use client";

/**
 * A generic airliner, seen from the side, in ten pieces.
 *
 * The shape is drawn from scratch: a tube fuselage, a swept wing, a
 * conventional fin and stabiliser, two underwing engines and tricycle gear.
 * It is deliberately no manufacturer's aircraft, because the data is not
 * about one type and a recognisable outline would say it was.
 *
 * Every piece carries the name of the part it stands for, so the drawing and
 * the figures cannot drift apart: a part the export stops sending has no
 * piece to draw, and the component says so rather than leaving a hole.
 */

/** The drawing's own coordinates, with room around the aircraft to come apart in. */
export const VIEW_WIDTH = 1120;
export const VIEW_HEIGHT = 620;

export type PieceName =
  | "Airframe and structure"
  | "Cockpit instruments and avionics"
  | "Cabin, cargo and pressurization"
  | "Doors and escape slides"
  | "Wings and flight controls"
  | "Engines and thrust"
  | "Landing gear, wheels and brakes"
  | "Fuel and hydraulic systems"
  | "Electrical system";

export type Piece = {
  name: PieceName;
  /**
   * What the drawing calls it. The full name is long enough that nine of
   * them collide around a small aircraft, so the drawing uses a short one
   * and the button's accessible name and the panel keep the full one.
   */
  short: string;
  /** Where it moves to when the aircraft comes apart, in drawing units. */
  offset: [number, number];
  /** Where its label and its button sit, in drawing units. */
  anchor: [number, number];
  /** The button's size in drawing units, never under 44px on screen. */
  hit: [number, number];
  /** Whether the label sits above its anchor or below it. */
  labelAbove: boolean;
  draw: (className: string) => React.ReactNode;
};

/* A row of evenly spaced marks: cabin windows, seats, electrical nodes. */
function row(from: number, to: number, step: number) {
  const marks: number[] = [];
  for (let x = from; x <= to; x += step) marks.push(x);
  return marks;
}

export const PIECES: Piece[] = [
  {
    name: "Airframe and structure",
    short: "Structure",
    offset: [-70, -210],
    anchor: [520, 300],
    hit: [300, 70],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        {/* The fuselage: a tube with a rounded nose and an upswept tail. */}
        <path
          d="M352 268 L652 268 L838 302 L838 316 L652 338 L352 338
             C322 338 304 322 304 303 C304 284 322 268 352 268 Z"
          fill="none"
        />
        {row(372, 628, 32).map((x) => (
          <rect key={x} x={x} y={292} width={13} height={13} rx={2} />
        ))}
      </g>
    ),
  },
  {
    name: "Cockpit instruments and avionics",
    short: "Cockpit",
    offset: [-160, -120],
    anchor: [300, 300],
    hit: [120, 90],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        {/* The nose cap, with the windscreen on it. */}
        <path
          d="M352 268 C322 268 304 284 304 303 C304 322 322 338 352 338
             L352 268 Z"
          fill="none"
        />
        <path d="M316 292 L346 286 L346 300 L314 302 Z" />
      </g>
    ),
  },
  {
    name: "Cabin, cargo and pressurization",
    short: "Cabin",
    offset: [-350, -68],
    anchor: [500, 318],
    hit: [280, 50],
    labelAbove: false,
    draw: (c) => (
      <g className={c}>
        {/* Seat backs along the cabin floor, and the hold beneath it. */}
        {row(378, 622, 26).map((x) => (
          <path key={x} d={`M${x} 318 L${x} 306 L${x + 9} 306 L${x + 9} 318`} fill="none" />
        ))}
        <line x1={366} y1={318} x2={648} y2={318} />
        <rect x={400} y={322} width={190} height={11} rx={2} fill="none" />
      </g>
    ),
  },
  {
    name: "Doors and escape slides",
    short: "Doors",
    offset: [470, -200],
    anchor: [412, 300],
    hit: [90, 80],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        <rect x={372} y={276} width={22} height={48} rx={6} fill="none" />
        <rect x={612} y={276} width={22} height={48} rx={6} fill="none" />
        {/* A slide, deployed from the forward door to the ground. */}
        <path d="M372 322 L330 392 L364 398 L394 324 Z" fill="none" />
      </g>
    ),
  },
  {
    name: "Wings and flight controls",
    short: "Wings and tail",
    offset: [200, 220],
    anchor: [700, 250],
    hit: [220, 120],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        {/* The wing from the side, then the fin and the stabiliser. */}
        <path d="M470 330 L612 330 L678 348 L516 348 Z" fill="none" />
        <path d="M676 268 L744 176 L790 178 L768 266 Z" fill="none" />
        <path d="M742 272 L846 250 L880 256 L792 280 Z" fill="none" />
      </g>
    ),
  },
  {
    name: "Engines and thrust",
    short: "Engines",
    offset: [-205, 168],
    anchor: [508, 372],
    hit: [130, 60],
    labelAbove: false,
    draw: (c) => (
      <g className={c}>
        <rect x={452} y={348} width={112} height={44} rx={21} fill="none" />
        <path d="M498 332 L548 332 L540 348 L506 348 Z" fill="none" />
        <line x1={476} y1={356} x2={476} y2={384} />
      </g>
    ),
  },
  {
    name: "Landing gear, wheels and brakes",
    short: "Landing gear",
    offset: [60, 150],
    anchor: [430, 400],
    hit: [260, 60],
    labelAbove: false,
    draw: (c) => (
      <g className={c}>
        <line x1={346} y1={338} x2={346} y2={382} />
        <circle cx={346} cy={392} r={11} fill="none" />
        <line x1={534} y1={344} x2={534} y2={382} />
        <circle cx={522} cy={392} r={11} fill="none" />
        <circle cx={548} cy={392} r={11} fill="none" />
      </g>
    ),
  },
  {
    name: "Fuel and hydraulic systems",
    short: "Fuel and hydraulics",
    offset: [-380, 150],
    anchor: [470, 330],
    hit: [220, 40],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        {/* Simple runs, not real plumbing: fuel out along the wing, a
            hydraulic line back through the fuselage. */}
        <path d="M398 334 L470 334 L540 342" fill="none" />
        <path d="M398 326 L600 326 L648 318" fill="none" />
        <circle cx={470} cy={334} r={5} fill="none" />
      </g>
    ),
  },
  {
    name: "Electrical system",
    short: "Electrical",
    offset: [400, 8],
    anchor: [560, 282],
    hit: [260, 36],
    labelAbove: true,
    draw: (c) => (
      <g className={c}>
        <path d="M352 282 L640 282 L700 296" fill="none" />
        {row(400, 616, 72).map((x) => (
          <circle key={x} cx={x} cy={282} r={5} />
        ))}
      </g>
    ),
  },
];
