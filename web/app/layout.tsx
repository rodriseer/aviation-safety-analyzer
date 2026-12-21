/**
 * The shell every page sits inside: the two fonts, the stylesheet and the
 * page title.
 */

import type { Metadata } from "next";
import { B612, Public_Sans } from "next/font/google";
import { ViewTransition } from "react";

import "./globals.css";

/**
 * Public Sans is the typeface of US government websites, which suits data
 * published by a US government agency. DESIGN.md allows weights 400, 600
 * and 700 and no other family for body text.
 */
const publicSans = Public_Sans({
  subsets: ["latin"],
  weight: ["400", "600", "700"],
  display: "swap",
  variable: "--font-public-sans",
});

/**
 * B612 was drawn by Airbus for cockpit screens. DESIGN.md allows it only
 * inside the alert display, so nothing else refers to this variable.
 */
const b612 = B612({
  subsets: ["latin"],
  weight: ["400", "700"],
  display: "swap",
  variable: "--font-b612",
});

export const metadata: Metadata = {
  title: "SkyLens: what goes wrong in aviation, and what would help",
  description:
    "SkyLens reads 12,317 safety reports sent to NASA by pilots, controllers, mechanics and cabin crews, and shows which kinds of problems really changed between 2024 and 2025.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${publicSans.variable} ${b612.variable}`}>
      <head>
        {/*
          Sections fade in on scroll and chart lines draw themselves, which
          means both start hidden. Without JavaScript nothing would ever
          reveal them, so this shows the finished state instead. It sits in
          <noscript>, so it costs a reader with JavaScript nothing.
        */}
        <noscript>
          <style>{
            `[data-reveal]{opacity:1 !important;transform:none !important}` +
            `[data-draw-sweep]{clip-path:none !important}` +
            `[data-draw-point]{opacity:1 !important}` +
            `[data-draw-bar]{transform:none !important}` +
            `[data-filter-dot="hidden"]{background:transparent !important;` +
            `border-color:var(--grey-mark) !important}`
          }</style>
        </noscript>
      </head>
      <body>
        {/*
          A cross-fade between pages. React's ViewTransition needs no
          configuration from Next.js 16.3 on, and a browser without the View
          Transitions API simply navigates with no animation.
          prefers-reduced-motion is handled in globals.css.
        */}
        {/* The first thing Tab reaches, so a keyboard reader can pass the
            bar without walking through every link. */}
        <a href="#main" className="skipLink">
          Skip to content
        </a>
        <ViewTransition>{children}</ViewTransition>
      </body>
    </html>
  );
}
