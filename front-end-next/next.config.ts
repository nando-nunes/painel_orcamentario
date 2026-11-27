import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    const api = process.env.SMDHC_API_URL ?? 'http://127.0.0.1:8000'
    return [
      { source: '/api/smdhc/saude/:path*', destination: `${api}/saude/:path*` },
      { source: '/api/smdhc/v1/:path*', destination: `${api}/v1/:path*` },
      { source: '/api/smdhc/painel/api/:path*', destination: `${api}/painel/api/:path*` },
    ]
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
