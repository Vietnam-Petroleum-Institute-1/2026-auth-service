import { Suspense } from 'react';

import { AccessPortal } from '@/components/features/access/AccessPortal/AccessPortal';

export default function AccessPage() {
  return (
    <Suspense fallback={<p className="p-8">Loading access workspace…</p>}>
      <AccessPortal />
    </Suspense>
  );
}
