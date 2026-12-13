import path from "node:path";
import type { NextConfig } from "next";

const isStaticExport = process.env.NEXT_EXPORT === "true";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  outputFileTracingRoot: path.join(__dirname),
  ...(isStaticExport ? { output: "export" as const } : {}),
};

export default nextConfig;
