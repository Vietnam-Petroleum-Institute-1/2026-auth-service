import type { NextConfig } from 'next';

const hostOrigins = (process.env.NEXT_PUBLIC_ALLOWED_HOST_ORIGINS ?? 'http://localhost:3000')
  .split(',')
  .map((o) => o.trim())
  .filter(Boolean)
  .join(' ');

// Lets the UI share a host with other apps under a path, e.g. /auth next to /hrm.
const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

const nextConfig: NextConfig = {
  ...(basePath ? { basePath } : {}),
  reactStrictMode: true,
  devIndicators: false,
  async headers() {
    return [
      {
        // The canvas may only be framed by allow-listed host applications.
        source: '/canvas',
        headers: [{ key: 'Content-Security-Policy', value: `frame-ancestors 'self' ${hostOrigins}` }],
      },
      {
        source: '/((?!canvas).*)',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'no-referrer' },
        ],
      },
    ];
  },
};

export default nextConfig;
