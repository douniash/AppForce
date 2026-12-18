import path from "node:path";
import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// Load repo-root .env so NEXT_PUBLIC_API_URL matches the API (port 8001).
loadEnvConfig(path.join(__dirname, "..", ".."));

const nextConfig: NextConfig = {
  reactStrictMode: true,
};

export default nextConfig;