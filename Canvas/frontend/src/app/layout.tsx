import type { Metadata } from 'next';
import { IBM_Plex_Sans } from 'next/font/google';

import './globals.css';

const plexSans = IBM_Plex_Sans({
  subsets: ['latin', 'vietnamese'],
  weight: ['400', '500', '600'],
  variable: '--font-plex-sans',
});

export const metadata: Metadata = {
  title: 'Đăng nhập · Viện Dầu khí Việt Nam',
  description: 'Đăng nhập một lần cho các ứng dụng của Viện Dầu khí Việt Nam.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={plexSans.variable}>
      <body>{children}</body>
    </html>
  );
}
