/**
 * The shell every page sits inside: the two fonts, the stylesheet and the
 * page title.
 */

import type { Metadata } from "next";
import { B612, Public_Sans } from "next/font/google";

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
      <body>{children}</body>
    </html>
  );
}
