import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { NextConfig } from "next";

// The Python API (FastAPI, src/api/main.py). The browser only ever talks to Next.js;
// /api/* is proxied so there is no CORS and no database credential in the frontend.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

// Sign-in settings for the browser. In production they come from the host's environment;
// locally they are read from the repo-root .env. Only these public values are taken from
// that file, never the secrets beside them. AUTH_REQUIRED is the same switch the API reads.
const PUBLIC_KEYS = ["NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "AUTH_REQUIRED"] as const;
function publicEnv(): Record<string, string> {
  const out: Record<string, string> = {};
  const file = resolve(process.cwd(), "..", ".env");
  const fromFile: Record<string, string> = {};
  if (existsSync(file)) {
    for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
      const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
      if (m && (PUBLIC_KEYS as readonly string[]).includes(m[1])) fromFile[m[1]] = m[2].replace(/^["']|["']$/g, "");
    }
  }
  for (const k of PUBLIC_KEYS) {
    const v = process.env[k] ?? fromFile[k];
    if (v && k !== "AUTH_REQUIRED") out[k] = v;
  }
  const flag = (process.env.AUTH_REQUIRED ?? fromFile.AUTH_REQUIRED ?? "").trim().toLowerCase();
  out.NEXT_PUBLIC_AUTH_REQUIRED = ["1", "true", "yes", "on"].includes(flag) ? "true" : "false";
  return out;
}

const nextConfig: NextConfig = {
  env: publicEnv(),
  cacheComponents: true,
  devIndicators: { position: "top-right" },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
