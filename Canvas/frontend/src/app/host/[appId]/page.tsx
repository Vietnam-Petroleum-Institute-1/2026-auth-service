import { notFound } from 'next/navigation';

import { HostFrame, HostProfile } from '@/components/features/host/HostFrame/HostFrame';

// Two fictional host applications embedding the same Canvas route with different app contexts.
const HOSTS: Record<string, HostProfile> = {
  operations: {
    appId: 'operations',
    hostName: 'Plant Ops Portal',
    tagline: 'Host A — production, plan and inventory for four sites',
    accent: '#24414f',
    nav: ['Shift log', 'Work orders', 'Analytics canvas', 'Equipment'],
  },
  sales: {
    appId: 'sales',
    hostName: 'Retail Sales Hub',
    tagline: 'Host B — downstream retail revenue and orders by region',
    accent: '#5a3d6b',
    nav: ['Orders', 'Customers', 'Analytics canvas', 'Price lists'],
  },
};

export default async function HostPage({ params }: { params: Promise<{ appId: string }> }) {
  const { appId } = await params;
  const profile = HOSTS[appId];
  if (!profile) notFound();
  return <HostFrame profile={profile} />;
}
