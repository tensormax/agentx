/** @type {import('next').NextConfig} */
const nextConfig = {
  // FastAPI serves the generated `out/` directory directly, so this project
  // must be a static export (no Next.js server/API routes).
  output: 'export',
  trailingSlash: true,
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
}

export default nextConfig
