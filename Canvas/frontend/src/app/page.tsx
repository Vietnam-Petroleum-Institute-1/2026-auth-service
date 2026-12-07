import { redirect } from 'next/navigation';

// Sign-in is the only page; every sign-in link and redirect already points at /access.
export default function HomePage() {
  redirect('/access');
}
