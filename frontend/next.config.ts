import type { NextConfig } from "next";

// The browser talks only to this site; API calls are passed on to the backend on the same computer. So the app also
// works from other devices (e.g. http://<this-pc-ip>:3000 on the same Wi-Fi), and the backend never has to be exposed.
const BACKEND = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND}/api/:path*` },
      { source: "/docs", destination: `${BACKEND}/docs` },
      { source: "/openapi.json", destination: `${BACKEND}/openapi.json` },
    ];
  },
  experimental: { proxyTimeout: 300_000 }, // reports and AI steps can take longer than the 30 s default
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
};

export default nextConfig;
