import type { NextConfig } from "next";

const isStaticExport = process.env.NEXT_EXPORT === "true";
const backendInternalUrl = process.env.BACKEND_INTERNAL_URL?.trim().replace(/\/+$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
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
