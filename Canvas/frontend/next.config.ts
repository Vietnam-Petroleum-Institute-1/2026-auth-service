import type { NextConfig } from 'next';

const hostOrigins = (process.env.NEXT_PUBLIC_ALLOWED_HOST_ORIGINS ?? 'http://localhost:3000')
  .split(',')
  .map((o) => o.trim())
  .filter(Boolean)
  .join(' ');

const nextConfig: NextConfig = {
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
