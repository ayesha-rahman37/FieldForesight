import type { ReactNode } from 'react';

export function PlanningPageHeader({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-5 py-5 shadow-sm sm:px-7">
    <div className="min-w-0"><p className="mb-1 text-xs font-bold tracking-wide text-emerald-800">FieldForesight</p>
      <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
      <p className="mt-2 max-w-prose text-sm leading-relaxed text-slate-600">{description}</p></div>
    {action && <div className="shrink-0">{action}</div>}
  </header>;
}
