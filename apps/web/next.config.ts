import path from "node:path";
import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// Load repo-root .env so NEXT_PUBLIC_API_URL matches the API (port 8001).
loadEnvConfig(path.join(__dirname, "..", ".."));

const apiOrigin = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8001";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  sassOptions: {
    includePaths: [path.join(__dirname, "node_modules")],
  },
  async rewrites() {
    return [{ source: "/api-proxy/:path*", destination: `${apiOrigin}/:path*` }];
  },
};

export default nextConfig;
