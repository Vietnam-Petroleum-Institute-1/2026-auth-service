import Link from 'next/link';

import { ApiStatus } from '@/components/features/home/ApiStatus/ApiStatus';

const APPS = [
  {
    id: 'operations',
    name: 'Operations Analytics',
    summary: 'Daily production, monthly plan (base & revised) and inventory for four synthetic sites.',
    try: 'Show actual and plan production by month for Site A in 2026',
  },
  {
    id: 'sales',
    name: 'Sales Analytics',
    summary: 'Daily revenue and orders for six products across five regions.',
    try: 'Compare revenue by region',
  },
];

export default function HomePage() {
  return (
    <main className="min-h-screen bg-paper px-6 py-12 text-ink" data-theme="paper">
      <div className="mx-auto max-w-4xl">
        <p className="font-mono text-xs tracking-[0.2em] text-ink-muted uppercase">Local demo · mock planner · synthetic data</p>
        <h1 className="mt-2 font-display text-5xl font-semibold tracking-tight">AI Analytics Canvas</h1>
        <p className="mt-3 max-w-2xl text-ink">
          Right-click the sheet, ask a question, and get charts, KPIs and tables built from real SQL on governed
          demo data. The planner here is a deterministic rule engine, not a language model.
        </p>
        <ApiStatus />
        <Link href="/access" className="mt-6 inline-flex rounded-sm bg-teal px-4 py-2 text-white hover:opacity-90">Microsoft sign-in & access management</Link>

        <div className="mt-10 grid gap-4 sm:grid-cols-2">
          {APPS.map((app) => (
            <section key={app.id} className="rounded-[3px] border border-plate-edge bg-plate p-5">
              <h2 className="font-display text-2xl font-semibold">{app.name}</h2>
              <p className="mt-1 text-sm text-ink-muted">{app.summary}</p>
              <p className="mt-3 font-mono text-xs text-ink-muted">Try: “{app.try}”</p>
              <div className="mt-4 flex flex-wrap gap-2 text-sm">
                <Link href={`/canvas?app=${app.id}`} className="rounded-sm bg-teal px-3 py-1.5 text-white">
                  Open canvas
                </Link>
                <Link href={`/host/${app.id}`} className="rounded-sm border border-plate-edge px-3 py-1.5 text-ink hover:bg-paper">
                  Open inside host app
                </Link>
                <Link href="/access" className="rounded-sm px-3 py-1.5 text-ink-muted hover:text-ink">
                  Manage sign-in and access
                </Link>
              </div>
            </section>
          ))}
        </div>
      </div>
    </main>
  );
}
