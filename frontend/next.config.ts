import type { NextConfig } from "next";

const BACKEND_ORIGIN =
  process.env.MUSIC_VIBE_BACKEND_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

const PROXY_CLIENT_MAX_BODY_SIZE =
  (process.env.MUSIC_VIBE_MAX_UPLOAD_SIZE?.trim() as NonNullable<
    NextConfig["experimental"]
  >["proxyClientMaxBodySize"]) || "500mb";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // Allow large lossless audio files (WAV/FLAC) and .mvibe.zip bundles
    // through the /api/* rewrite proxy (Next.js defaults to 10MB).
    proxyClientMaxBodySize: PROXY_CLIENT_MAX_BODY_SIZE,
    proxyTimeout: 120_000,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${BACKEND_ORIGIN}/api/:path*`,
      },
    ];
  },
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
