import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Disable compression to prevent SSE event buffering
  // This ensures real-time token streaming works correctly
  compress: false,

  // Environment variables exposed to the browser
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  },
};

export default nextConfig;
