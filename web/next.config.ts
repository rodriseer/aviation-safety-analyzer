import type { NextConfig } from "next";

/**
 * "export" makes the build write plain HTML, CSS and JavaScript to out/,
 * with no Node server behind it. The site can then be hosted anywhere.
 *
 * This setting is also a guard rail: a static export cannot contain API
 * routes or server-side data fetching, so if anyone later adds one, the
 * build fails instead of quietly needing a server.
 */
const nextConfig: NextConfig = {
  output: "export",

  /**
   * Pin the project root to this folder.
   *
   * Next.js guesses the root by looking upwards for a lock file. There is a
   * stray package-lock.json in the home folder above this one, so without
   * this line Next.js treats the whole home folder as the project and the
   * type check reads every file in it. That took 3.7 hours once.
   */
  turbopack: {
    root: import.meta.dirname,
  },

  /**
   * Next.js writes an AGENTS.md of hints for AI coding tools on every run.
   * Nothing in this project reads it, and it is not a file I wrote, so it
   * is turned off rather than left in the repository.
   */
  agentRules: false,

  /**
   * agentRules above stops one of the two writers; this stops the other,
   * which appends upgrade instructions to the same AGENTS.md on every dev
   * run. Both are needed to keep the file out of the repository.
   */
  experimental: {
    agentUpgrade: false,
  },
};

export default nextConfig;
