import type { NextConfig } from "next";

const config: NextConfig = {
  devIndicators: false,
  agentRules: false,
  experimental: { agentUpgrade: false },
  async rewrites() {
    const backend = (
      process.env.REPOPULSE_BACKEND_URL ||
      process.env.NEXT_PUBLIC_REPOPULSE_API_URL ||
      "http://127.0.0.1:8001"
    ).replace(/\/$/, "");
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

export default config;
