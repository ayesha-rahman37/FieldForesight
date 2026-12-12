import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../../api/client';
import { useLanguage } from '../../context/LanguageContext';

type Forecast = { crop: string; season: string; district: string; year: number; yield_t_ha: number; trained_yield_t_ha: number };
type Report = {
  forecasts: Forecast[]; selected_model: string; trained_model: string;
  train_years: number[]; test_years: number[]; train_rows: number; test_rows: number; unmatched_test_rows: number;
  test_metrics: Record<string, {mae: number; rmse: number}>;
};

export function SeasonalYieldCard({ crop, district, lockedSeason }: {crop: string; district: string; lockedSeason?: string}) {
  const {t} = useLanguage();
  const [data, setData] = useState<Report>();
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const [season, setSeason] = useState(() => new URLSearchParams(window.location.search).get('season') ?? '');
  useEffect(() => {
    const ctrl = new AbortController();
    api.get<Report>('/api/seasonal-yield', {signal: ctrl.signal})
      .then(({data}) => { setData(data); setState('ready'); })
      .catch(() => { if (!ctrl.signal.aborted) setState('error'); });
    return () => ctrl.abort();
  }, [attempt]);
  const available = data?.forecasts.filter(f => f.crop.toLowerCase() === crop.toLowerCase()
    && f.district.toLowerCase() === district.toLowerCase()
    && (!lockedSeason || f.season.toLowerCase() === lockedSeason.toLowerCase())) ?? [];
  const result = available.find(f => f.season === season) ?? available[0];

  return <section className="overflow-hidden rounded-3xl border border-emerald-200 bg-white shadow-sm" aria-labelledby="seasonal-heading">
    <header className="flex flex-wrap items-start justify-between gap-4 border-b border-emerald-100 bg-emerald-50/90 px-5 py-5 sm:px-7">
      <div><p className="text-xs font-bold uppercase tracking-[.16em] text-emerald-800">{t('মৌসুমি পরিকল্পনা', 'Seasonal planning')}</p>
        <h2 id="seasonal-heading" className="mt-1 text-2xl font-bold text-slate-900">{t('মৌসুমি ফলন', 'Seasonal Yield')}</h2>
        <p className="mt-1 text-sm text-slate-600">{t('নিচের ফলন চার্টে ফসল ও জেলা বদলাতে পারবেন।', 'Change the crop and district in the yield trend below.')}</p></div>
      <div className="flex flex-wrap items-center gap-3"><span className="rounded-full bg-white px-3 py-1.5 text-sm font-semibold text-emerald-900 ring-1 ring-emerald-200">{crop} · {district}</span>
        <a href={crop.toLowerCase() === 'jute' ? 'https://www.bamis.gov.bd/en/calendar/1/10/' : 'https://www.bamis.gov.bd/en/calendar'} target="_blank" rel="noreferrer" className="text-sm font-semibold text-emerald-800 underline underline-offset-4">{t('সরকারি ফসল পঞ্জিকা (BAMIS)', 'Official crop calendar (BAMIS)')}</a></div>
    </header>
    <div className="space-y-4 px-5 py-5 sm:px-7">
      {state === 'loading' && <p role="status" className="text-slate-600">{t('মৌসুমি ফলন লোড হচ্ছে…', 'Loading seasonal forecast…')}</p>}
      {state === 'error' && <p role="status" className="text-slate-600">{t('এখন মৌসুমি ফলন পাওয়া যাচ্ছে না।', 'Seasonal forecast is not available right now.')}{' '}<button type="button" className="font-semibold text-emerald-800 underline" onClick={() => { setState('loading'); setAttempt(value => value + 1); }}>{t('আবার চেষ্টা করুন', 'Retry')}</button></p>}
      {data && !result && <p className="rounded-xl bg-slate-50 p-4 text-slate-700">{t('এই ফসল ও জেলার জন্য মৌসুমি ডেটা নেই।', 'No seasonal data for this crop and district.')}</p>}
      {data && result && <>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4"><label className="block text-sm font-semibold text-slate-800" htmlFor="seasonal-season">{t('মৌসুম', 'Season')}</label>
            <select id="seasonal-season" className="mt-3 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:ring-2 focus:ring-emerald-500" value={result.season} onChange={event => setSeason(event.target.value)}>
              {available.map(forecast => <option key={forecast.season}>{forecast.season}</option>)}
            </select><p className="mt-2 text-xs text-slate-600">{t('ফলন অনুমানের বছর', 'Estimate year')}: {result.year}</p></div>
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4"><p className="text-sm font-semibold text-emerald-900">{t('ব্যবহৃত ফলন অনুমান', 'Selected yield estimate')}</p>
            <p className="mt-2 text-2xl font-bold text-emerald-950">{result.yield_t_ha.toFixed(2)} <span className="text-sm font-semibold">t/ha</span></p><p className="mt-2 text-xs text-emerald-900">{data.selected_model}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4"><p className="text-sm font-semibold text-slate-800">{t('প্রশিক্ষিত মডেলের অনুমান', 'Trained-model estimate')}</p>
            <p className="mt-2 text-2xl font-bold text-slate-900">{result.trained_yield_t_ha.toFixed(2)} <span className="text-sm font-semibold">t/ha</span></p><p className="mt-2 text-xs text-slate-600">{data.trained_model}</p></div>
        </div>
        <Link className="inline-flex min-h-11 items-center rounded-xl bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 focus-visible:ring-2 focus-visible:ring-emerald-500" to={{
          pathname: '/market-profit', search: new URLSearchParams({ crop, district, season: result.season, year: String(result.year), yield: String(result.yield_t_ha) }).toString(),
        }}>{t('এই ফলন দিয়ে লাভ হিসাব করুন', 'Use this yield to estimate profit')} <span aria-hidden="true" className="ml-2">→</span></Link>
        <details className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700">
          <summary className="cursor-pointer font-semibold text-slate-900">{t('মডেলের যাচাই', 'Model validation')}</summary>
          <p className="my-2">{t('ট্রেনিং', 'Training')}: {data.train_years.join('–')} ({data.train_rows}) · {t('টেস্ট', 'Test')}: {data.test_years.join('–')} ({data.test_rows}). {data.unmatched_test_rows} {t('রেকর্ডের জন্য আগের তথ্য ছিল না।', 'test records lacked matching prior history.')}</p>
          <div className="overflow-x-auto"><table className="min-w-72 text-left"><thead><tr><th scope="col">{t('মডেল', 'Model')}</th><th scope="col">MAE (t/ha)</th><th scope="col">RMSE (t/ha)</th></tr></thead>
            <tbody>{Object.entries(data.test_metrics).map(([name, score]) => <tr key={name}><td className="py-1 pr-3">{name}</td><td>{score.mae.toFixed(3)}</td><td>{score.rmse.toFixed(3)}</td></tr>)}</tbody></table></div>
          <p className="mt-2">{t('কম MAE ভালো। ভবিষ্যতের অজানা আবহাওয়া ব্যবহার করা হয়নি।', 'Lower MAE is better. Unknown future seasonal weather was not used.')}</p>
        </details>
      </>}
    </div>
  </section>;
}
