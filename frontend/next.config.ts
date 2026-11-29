import type { NextConfig } from "next";

const isStaticExport = process.env.NEXT_EXPORT === "true";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  ...(isStaticExport
    ? { output: "export" as const }
    : {
        async rewrites() {
          return [
            { source: "/dashboard", destination: "/" },
            { source: "/simulation", destination: "/" },
            { source: "/overview", destination: "/" },
            { source: "/settings", destination: "/" },
          ];
        },
      }),
};

export default nextConfig;
