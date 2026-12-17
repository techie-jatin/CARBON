import type { NextConfig } from "next";

const isGitHubPages = process.env.GITHUB_PAGES === "true";
const basePath = process.env.NEXT_PUBLIC_BASE_PATH || (isGitHubPages ? "/CARBON" : "");

const nextConfig: NextConfig = {
  ...(isGitHubPages
    ? { output: "export", trailingSlash: true, distDir: "out" }
    : {}),
  ...(basePath ? { basePath } : {}),
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
