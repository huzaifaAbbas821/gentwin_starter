import type { NextConfig } from "next";

/** The GenTwin backend (Flask, backend/app.py). Change with BACKEND_URL=... if it runs elsewhere. */
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  /** the browser calls /api/... on this site; Next.js forwards it to the backend (no CORS needed) */
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
};

export default nextConfig;
