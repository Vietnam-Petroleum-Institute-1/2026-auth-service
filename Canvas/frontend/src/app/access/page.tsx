import { Suspense } from 'react';

import { SignInGate } from '@/components/features/access/SignInGate/SignInGate';

export default function AccessPage() {
  return (
    <Suspense>
      <SignInGate />
    </Suspense>
  );
}
