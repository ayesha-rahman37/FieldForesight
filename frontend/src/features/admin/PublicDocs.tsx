import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { api, diagramDefaults, endpoint } from './docsModule';
import type { Content, Contributor } from './docsModule';

type ModelStatus = { status: string; dataset_version?: string; seasonal_model_files?: number };
type WeatherStatus = { available: boolean; source?: string; is_stale?: boolean; daily?: { date: string }[] };
const base = 'rounded-xl border border-emerald-100 bg-white p-5 text-slate-900';
const positive = 'rounded-full border border-emerald-200 px-3 py-1.5 text-sm font-semibold text-emerald-900 underline-offset-4 hover:underline';
const repo = 'https://github.com/ayesha-rahman37/FieldForesight';

function Diagram({ labels, caption }: { labels: string[]; caption: string }) {
  return <figure className="my-4 rounded-lg bg-slate-50 p-3">
    <svg viewBox="0 0 420 210" role="img" aria-label={labels.join(' then ')} className="mx-auto block w-full max-w-sm">
      {labels.map((label, i) => <g key={label} transform={'translate(45 ' + (i * 51 + 5) + ')'}>
        <rect width="330" height="33" rx="9" fill="#e6f7ed" stroke="#5eaa82" />
        <text x="165" y="21" textAnchor="middle" fontSize="14" fill="#12342a">{label}</text>
        {i < labels.length - 1 && <path d="M165 34 V46 m-5 -4 5 5 5 -5" stroke="#35765a" fill="none" />}
      </g>)}
    </svg><figcaption className="text-center text-sm text-slate-700">{caption}</figcaption>
  </figure>;
}

function TeamCard({ person }: { person: Contributor }) {
  const [failedImage, setFailedImage] = useState(false);
  return <li className="flex min-w-0 items-center gap-3 rounded-lg border p-3">
    {person.image_url && !failedImage ? <img className="h-12 w-12 rounded-full object-cover" loading="lazy" referrerPolicy="no-referrer" src={person.image_url} alt="" onError={() => setFailedImage(true)} /> : <span aria-hidden="true" className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-emerald-100 font-bold">{person.name.slice(0, 1)}</span>}
    <div className="min-w-0"><p className="font-semibold">{person.name}</p><p className="text-sm">{person.role}</p>
      {person.contact_email && <a className="break-all text-sm underline" href={'mailto:' + person.contact_email}>{person.contact_email}</a>}</div>
  </li>;
}

export function PublicDocs({ initial }: { initial: Content }) {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [content, setContent] = useState<Content | null>(null);
  const [access, setAccess] = useState<'loading' | 'open' | 'closed' | 'failed'>('loading');
  const [model, setModel] = useState<ModelStatus | null>(null);
  const [weather, setWeather] = useState<WeatherStatus | null>(null);
  const [checked, setChecked] = useState('');
  const [query, setQuery] = useState('');
  const [reload, setReload] = useState(0);
  const admin = user?.role === 'admin';
  useEffect(() => {
    const timer = window.setInterval(() => setReload(x => x + 1), 60_000);
    const onFocus = () => setReload(x => x + 1);
    window.addEventListener('focus', onFocus);
    return () => { window.clearInterval(timer); window.removeEventListener('focus', onFocus); };
  }, []);
  useEffect(() => {
    let active = true;
    api.get<{ content: Content | null }>(endpoint).then(({ data }) => {
      if (!active) return;
      setContent(data.content ?? initial);
      setAccess('open');
      return Promise.allSettled([
        api.get<ModelStatus>('/api/models/status'),
        api.get<WeatherStatus>('/api/weather/forecast', { params: { region: 'Rangpur', days: 7 } }),
      ]).then(([modelResult, weatherResult]) => {
        if (!active) return;
        setModel(modelResult.status === 'fulfilled' ? modelResult.value.data : null);
        setWeather(weatherResult.status === 'fulfilled' ? weatherResult.value.data : null);
        setChecked(new Date().toLocaleString());
      });
    }).catch((cause: { response?: { status?: number } }) => {
      if (active) { setContent(null); setAccess(cause.response?.status === 404 ? 'closed' : 'failed'); }
    });
    return () => { active = false; };
  }, [initial, reload]);

  const sections = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (content?.sections ?? []).filter(s => !q || (s.title + ' ' + s.body).toLowerCase().includes(q));
  }, [content, query]);

  function download() {
    if (!content) return;
    const headings = content.sections.map(s => '## ' + s.title + '\n\n' + s.body + (s.diagram?.length ? '\n\n' + s.diagram.join(' → ') : ''));
    const team = content.contributors.map(c => '- ' + c.name + ': ' + c.role + (c.contact_email ? ' (' + c.contact_email + ')' : ''));
    const text = ['# FieldForesight', ...headings, '## Team: Code Catalysts', ...team, 'Source: ' + repo].join('\n\n');
    const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'FieldForesight-docs.md'; link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (access !== 'open' || !content) return <main className="mx-auto max-w-3xl space-y-4 px-4 py-12">
    <h1 className="text-2xl font-bold">{t('প্রজেক্ট ডকুমেন্টেশন', 'Project documentation')}</h1>
    <p role="status">{access === 'closed' ? t('ডকুমেন্টেশন এখন পাবলিক নয়।', 'Documentation is not publicly available at this time.') : access === 'failed' ? t('ডকুমেন্টেশন লোড হয়নি।', 'The documentation could not be loaded.') : t('লোড হচ্ছে…', 'Loading…')}</p>
    {access === 'failed' && <button className={positive} onClick={() => { setAccess('loading'); setReload(x => x + 1); }}>{t('আবার চেষ্টা করুন', 'Retry')}</button>}
    {admin && <Link className="ml-3 underline" to="/docs/admin">Docs publishing</Link>}
  </main>;

  return <main className="mx-auto max-w-6xl space-y-5 px-4 py-8 sm:px-6">
    <header className="rounded-2xl bg-emerald-950 p-6 text-white sm:p-9 print:bg-white print:text-black">
      <p className="text-sm font-semibold uppercase tracking-wider text-emerald-200 print:text-black">FieldForesight / AgriSphere AI</p>
      <h1 className="mt-2 text-3xl font-bold sm:text-4xl">{t('প্রজেক্ট ডকুমেন্টেশন', 'Project documentation')}</h1>
      <p className="mt-3 max-w-2xl">{t('ফলন অনুমান থেকে বাজারদর ও খামার পরিকল্পনা।', 'From a district yield estimate to an informed private farm plan.')}</p>
      <div className="mt-4 flex flex-wrap gap-3 print:hidden"><Link className="underline" to="/yield-insights?crop=Rice&region=Rangpur&season=Boro">{t('রংপুর বোরো ডেমো', 'Rangpur Boro demo')}</Link>
        {admin && <Link className="underline" to="/docs/admin">Docs publishing</Link>}</div>
    </header>
    <section className={base} aria-labelledby="system-status">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 id="system-status" className="text-xl font-bold">{t('লাইভ সিস্টেমের অবস্থা', 'Live system status')}</h2>
        <button type="button" className={positive + ' print:hidden'} onClick={() => { setChecked(''); setReload(x => x + 1); }}>{t('আবার যাচাই করুন', 'Recheck')}</button></div>
      <dl className="mt-3 grid gap-4 sm:grid-cols-2"><div><dt className="font-semibold">{t('মডেল ক্যাটালগ', 'Model catalog')}</dt>
        <dd>{!checked ? t('যাচাই হচ্ছে…', 'Checking…') : model?.status === 'ready' ? (model.seasonal_model_files ?? '—') + ' ' + t('মডেল ফাইল প্রস্তুত', 'model files ready') + (model.dataset_version ? ' · ' + model.dataset_version : '') : t('প্রস্তুত বলে যাচাই হয়নি', 'Not verified as ready')}</dd></div>
        <div><dt className="font-semibold">{t('রংপুরের আবহাওয়া', 'Rangpur weather')}</dt><dd>{!checked ? t('যাচাই হচ্ছে…', 'Checking…') : weather?.available ? (weather.daily?.length ?? 0) + ' ' + t('দিন', 'days') + ' · ' + (weather.source ?? t('উৎস অজানা', 'source unknown')) + (weather.is_stale ? ' · ' + t('ক্যাশ করা পুরোনো তথ্য', 'stale cache') : '') : t('পাওয়া যায়নি', 'Unavailable')}</dd></div></dl>
      {checked && <p className="mt-2 text-sm text-slate-600">{t('শেষ যাচাই: ', 'Checked: ')}{checked}</p>}
    </section>
    <div className="flex flex-wrap items-end gap-3 print:hidden"><label className="grow text-sm font-semibold">{t('ডকুমেন্টেশন খুঁজুন', 'Search documentation')}
      <input type="search" value={query} onChange={e => setQuery(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white p-2 text-slate-900" /></label>
      <button type="button" className={positive} onClick={download}>Markdown</button><button type="button" className={positive} onClick={() => window.print()}>{t('প্রিন্ট / PDF', 'Print / PDF')}</button></div>
    <nav aria-label={t('ডকুমেন্টেশনের অংশ', 'Documentation sections')} className="flex flex-wrap gap-2 print:hidden">
      {sections.map(s => <a key={s.id} href={'#' + s.id} className={positive}>{s.title}</a>)}
      {!query.trim() && <a href="#contributors" className={positive}>{t('দল', 'Team')}</a>}
    </nav>
    {sections.length === 0 && <p role="status">{t('কোনো ফল পাওয়া যায়নি।', 'No sections match this search.')}</p>}
    <div className="grid gap-4 md:grid-cols-2">{sections.map(s => <section key={s.id} id={s.id} className={base + ' scroll-mt-24'}>
       <h2 className="text-xl font-bold">{s.title}</h2><p className="mt-2 whitespace-pre-line leading-relaxed text-slate-700">{s.body}</p>
       {s.id === 'architecture' && <Diagram labels={s.diagram?.length ? s.diagram : diagramDefaults.architecture} caption={t('সিস্টেমের গঠন', 'System architecture')} />}
       {s.id === 'data-flow' && <Diagram labels={s.diagram?.length ? s.diagram : diagramDefaults['data-flow']} caption={t('ডেটা থেকে সিদ্ধান্ত', 'Data flow')} />}
    </section>)}</div>
    {!query.trim() && <section id="contributors" className={base + ' scroll-mt-24'}><h2 className="text-xl font-bold">{t('দল: Code Catalysts', 'Team: Code Catalysts')}</h2>
      {content.contributors.length ? <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{content.contributors.map((person, i) => <TeamCard key={person.name + i} person={person} />)}</ul> : <p className="mt-2">{t('সবার জন্য অনুমোদিত টিম তথ্য প্রকাশ করা হলে এখানে দেখা যাবে।', 'Individual contributor details appear here after approval for public sharing.')}</p>}
    </section>}
    <section className={base}><h2 className="text-xl font-bold">{t('সোর্স কোড ও API', 'Source code and API')}</h2>
      <div className="mt-3 flex flex-wrap gap-3"><a className="underline" href={repo}>GitHub / README</a><Link className="underline" to="/security">{t('নিরাপত্তা ও আর্কিটেকচার', 'Security and architecture')}</Link>
        {import.meta.env.DEV && <a className="underline" href={(import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/[/]+$/, '') + '/docs'}>Local Swagger</a>}</div>
    </section>
  </main>;
}
