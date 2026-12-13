import path from "node:path";
import type { NextConfig } from "next";

const isStaticExport = process.env.NEXT_EXPORT === "true";
const backendInternalUrl = process.env.BACKEND_INTERNAL_URL?.trim().replace(/\/+$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  outputFileTracingRoot: path.join(__dirname),
  ...(isStaticExport ? { output: "export" as const } : {}),
  ...(!isStaticExport && backendInternalUrl
    ? {
        async rewrites() {
          return [
            {
              source: "/api/:path*",
              destination: `${backendInternalUrl}/api/:path*`,
            },
            {
              source: "/health",
              destination: `${backendInternalUrl}/health`,
            },
          ];
        },
      }
    : {}),
};

export default nextConfig;
