import type { Metadata } from 'next';
import { Barlow_Condensed, IBM_Plex_Mono, IBM_Plex_Sans } from 'next/font/google';

import { ModalContainer } from '../components/common/Modal';
import { NotificationContainer } from '../components/common/Notification';

import '@xyflow/react/dist/style.css';
import './globals.css';
import { SessionBoundary } from '@/components/features/access/SessionBoundary/SessionBoundary';

const barlow = Barlow_Condensed({
  subsets: ['latin', 'vietnamese'],
  weight: ['500', '600', '700'],
  variable: '--font-barlow',
});
const plexSans = IBM_Plex_Sans({
  subsets: ['latin', 'vietnamese'],
  weight: ['400', '500', '600'],
  variable: '--font-plex-sans',
});
const plexMono = IBM_Plex_Mono({
  subsets: ['latin', 'vietnamese'],
  weight: ['400', '500'],
  variable: '--font-plex-mono',
});

export const metadata: Metadata = {
  title: 'AI Analytics Canvas',
  description: 'Ask a data question, get governed charts on a shared canvas.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${barlow.variable} ${plexSans.variable} ${plexMono.variable}`}>
      <body>
        <SessionBoundary>{children}</SessionBoundary>
        <ModalContainer />
        <NotificationContainer />
      </body>
    </html>
  );
}
