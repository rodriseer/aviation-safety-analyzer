# AVERTIQ design system

The rules every page of the AVERTIQ site follows. If a choice is not covered here, pick the quieter option and add the rule to this file.

## Personality

Calm, precise and factual, like a safety briefing. The cockpit appears once, as a real instrument (the alert display in the header). Everything else reads like a well-made report on paper.

- Feels like: an NTSB or ASRS briefing, an approach chart, a good newspaper data story.
- Does not feel like: a sci-fi HUD, a SaaS dashboard, a Tailwind starter template, a generic AI landing page.

## Typography

- **Public Sans** (400, 600, 700) for everything. It is the typeface of US government websites, which fits public government data.
- **B612** (400, 700) only inside the alert display. Airbus designed it for cockpit screens.
- Load both with `next/font/google`. No other font families.

| Role | Size / line height | Weight |
|---|---|---|
| h1 | 52px / 1.06, letter-spacing -0.02em | 700 |
| h2 | 36px / 1.15, letter-spacing -0.015em | 700 |
| h3 | 19 to 28px / 1.2 to 1.35 | 700 |
| Body | 17px / 1.6 | 400 |
| Small | 14 to 15px / 1.5 | 400 |
| Label, caption | 13px / 1.5 (never smaller) | 400 or 600 |

- Numbers in tables, charts and stats use `font-variant-numeric: tabular-nums`.
- Uppercase only inside the alert display. No uppercase labels anywhere else.

## Color

Defined once as CSS variables in `globals.css`. Nothing else gets a color.

```css
--paper: #FFFFFF;        /* page background */
--ink: #212121;          /* main text */
--ink-2: #323A45;        /* secondary text */
--ink-3: #5B616B;        /* labels, captions, axis text */
--rule: #D6DADE;         /* section dividers */
--rule-light: #E6E9EC;   /* row dividers */
--rule-dark: #1B52A8;    /* dividers on the NASA blue header and footer */
--blue: #105BD8;         /* clickable or selected on white: links, selected, focus */
--blue-tint: #E3EDFB;    /* background of a selected row */
--blue-on-dark: #A8C8FF; /* links, focus and the primary button on NASA blue */
--red-mark: #FC3D21;     /* NASA red: dots, bars and ticks for "changed" on white */
--red-text: #C1271D;     /* text for "changed" on white */
--red-on-dark: #FF6A4D;  /* only on dark: the alert display's red rows */
--dark: #0B3D91;         /* NASA blue: nav bar, header and footer */
--bezel: #161C24;        /* alert display frame */
--screen: #0B0F14;       /* alert display screen */
--on-dark: #FFFFFF;      /* text on NASA blue */
--on-dark-2: #C3CBD6;    /* secondary text on NASA blue */
--grey-mark: #8A8F98;    /* "no real change" bars */
--empty: #E6E9EC;        /* empty cells, chart tracks */
```

What color means:
- **Red** = changed by more than chance. Nothing else is red. Not a button,
  not a link, not a step number, not a warning: if it is red, a test said the
  change was bigger than chance.
- **Blue** = you can click it, or it is the thing you picked.
- **Grey** = no real change.
- **Ink** = everything else.

Red has two values because one cannot do both jobs. NASA red `#FC3D21` reaches
3.6:1 on white, which is enough for a bar, a dot or a tick and not enough for
text; writing uses `#C1271D` at 5.9:1. On the alert display's near-black screen
both are replaced by `#FF6A4D`.

**Red never sits on NASA blue.** The pair is 2.8:1, below the 3:1 a mark needs
and far below the 4.5:1 text needs. The header, the nav bar and the footer are
NASA blue, so a "changed" mark cannot be drawn on any of them.

Measured contrast, all passing: ink 16.1:1, secondary 11.5:1, captions 6.2:1,
link blue 6.0:1 and red text 5.9:1, all on white; white on NASA blue 10.0:1;
secondary on NASA blue 6.1:1; links on NASA blue 5.9:1. Marks against white:
NASA red 3.6:1 and the grey 3.3:1, both over the 3:1 bar. The grey is the
thinnest margin in the set, which is why it is never used for text.

The alert display keeps its own dark bezel and near-black screen, which do not
change with the page around them: it is an instrument, not a panel.

## Spacing and shape

- 4px base. Use only: 4, 8, 12, 16, 24, 32, 48, 64, 88.
- Sections: 88 to 96px top and bottom padding. Content max width 1200px, side padding 40px (20px on phones).
- Radius: 2px for buttons, 4px for panels and figures, 10px only for the alert display bezel.
- Borders: 1px rules. A 2px top rule marks emphasis (a briefing card, a selected panel).
- No shadows. No gradients. No blur.

## Components

- **Buttons:** rectangular, 2px radius, min height 44px (48px for the main call to action). Primary: amber on dark, or ink on paper. Secondary: 1px ink outline.
- **Sections:** separated by 1px rules, not boxed in cards. Never put a card inside a card.
- **Charts:** hand-built SVG or CSS, no chart library defaults. 2024 is hollow grey, 2025 is filled ink, amber only for significant changes. Always label units and state the data window (January to September).
- **Lists of fixes:** each item shows the fix, its source (reporter or similar report) and the ACN it came from.
- **Toggles:** real `<button>` elements with `aria-pressed`.

## Motion

Motion only explains something: the 100-square grid filling, range bars sliding, the door and slide, the AI check dots.

Also allowed:

- A section fading in and rising 8px as it scrolls into view, once.
- A chart drawing itself the first time it scrolls into view, once.
- A hover tooltip giving the exact number behind a mark.
- A cross-fade between pages, where the Next.js version supports view
  transitions. It does: React's `<ViewTransition>` needs no configuration from
  Next.js 16.3.

Rules for all of it:

- 300 to 800ms, ease or ease-out, small stagger allowed.
- Everything runs once. Nothing pulses, glows, loops or replays on scroll.
- Respect `prefers-reduced-motion`: show the final state with no animation,
  including page cross-fades (`::view-transition-old`, `-new` and `-group` get
  `animation-duration: 0s`).
- Content is never hidden waiting for motion. Without JavaScript, every
  section that fades in must already be visible.

## Copy

- Plain words and short sentences. Explain before showing numbers.
- Every number with its total: "79 of 4,685 reports", not just "1.69%".
- Plain problem names first ("Wrong speed"), NASA's label second and smaller.
- Typography: curly quotes and apostrophes, × for "times", en dash for ranges (2023–2025), → for change (5.7% → 8.2%).
- Never imply NASA affiliation. Footer on every page: "Independent project, not affiliated with NASA. Data from NASA ASRS."
- AI-written text is labeled as AI-written and always cites its report.

## Do not use

Inter, cyan, neon glow, glassmorphism, gradient washes, emoji, icon tiles above headings, pill buttons, uppercase monospace labels, "AI-powered" badges, live or pulsing dots, card grids, numbered eyebrows like "01 · DETECT", stock photos.

**NASA's colors are used on purpose** — NASA blue, NASA red and the greys above
— because the data is NASA's and the subject is aviation.

**NASA's marks are never used.** Not the insignia (the blue "meatball"), not the
logotype (the red "worm"), not the NASA seal, and not NASA's lettering style.
The colors are not a licence to borrow the identity: the site carries the
AVERTIQ logo and says on every page that it is independent of NASA.

## Accessibility

- Text contrast at least 4.5:1 (3:1 for text 24px and up, and for chart marks).
- Real `<button>` and `<a href>` elements. Panels that change on click use `aria-live="polite"`.
- Touch targets at least 44px.
- Every page works at 390px wide: columns stack, tables scroll sideways in their own box.
- Charts have a text alternative (`role="img"` with `aria-label`, or a sentence next to them).

## Changelog

- 2026-12-15: First version, from the approved mockup.
- 2026-12-16: Added --rule-dark. The dark header and footer need a divider, and --rule is only legible on paper.
- 2026-12-16: Color direction C. The header and footer go navy (--dark #0F1B2D, --rule-dark #22314A), and --blue, --blue-tint and --blue-on-dark carry everything clickable or selected. Amber is now reserved for one meaning: changed by more than chance. The primary button and the step numbers, which were amber, are blue. Motion gains scroll fade-ins, charts that draw once, hover tooltips and page cross-fades.
