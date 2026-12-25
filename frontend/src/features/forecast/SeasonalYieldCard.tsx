import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchSeasonalReport, fetchLatestHistoricalObservation, matchingSeasonalForecasts, type HistoricalObservation, type SeasonalReport } from '../../api/seasonalYield';
import { useLanguage } from '../../context/LanguageContext';

type Props = {
  crop: string; district: string; lockedSeason?: string; preferredSeason?: string;
  suppliedReport?: SeasonalReport; compact?: boolean;
  onSeasonChange?: (season: string) => void;
  onEstimate?: (estimate: number | null) => void;
};

export function SeasonalYieldCard({ crop, district, lockedSeason, preferredSeason, suppliedReport, compact, onSeasonChange, onEstimate }: Props) {
  const {t} = useLanguage();
  const [fetched,setFetched] = useState<SeasonalReport>();
  const [state,setState] = useState<'loading'|'ready'|'error'>('loading');
  const [attempt,setAttempt] = useState(0);
  const [season,setSeason] = useState(preferredSeason || '');
  const [observed,setObserved] = useState<{key:string;value:HistoricalObservation|null}>();
  const historyKey=JSON.stringify([crop,district]);
  useEffect(() => {
    if(suppliedReport) return;
    const controller=new AbortController();
    setState('loading');
    fetchSeasonalReport(controller.signal).then(data=>{if(!controller.signal.aborted){setFetched(data);setState('ready')}})
      .catch(()=>{if(!controller.signal.aborted){setFetched(undefined);setState('error')}});
    return ()=>controller.abort();
  },[attempt,suppliedReport]);
  useEffect(()=>{
    const ctrl=new AbortController();
    fetchLatestHistoricalObservation(crop,district,ctrl.signal).then(value=>{
      if(!ctrl.signal.aborted)setObserved({key:historyKey,value});
    }).catch(()=>{if(!ctrl.signal.aborted)setObserved({key:historyKey,value:null})});
    return ()=>ctrl.abort();
  },[historyKey,crop,district]);
  useEffect(()=>{if(preferredSeason!==undefined)setSeason(preferredSeason)},[preferredSeason]);
  const data=suppliedReport || fetched;
  const available=data ? matchingSeasonalForecasts(data,crop,district) : [];
  const result=lockedSeason ? available.find(f=>f.season.toLowerCase()===lockedSeason.toLowerCase()) :
    available.find(f=>f.season.toLowerCase()===season.toLowerCase()) || available[0];
  useEffect(()=>{
    onEstimate?.(result?.yield_t_ha ?? null);
    if(result && !lockedSeason && result.season!==season) {setSeason(result.season);onSeasonChange?.(result.season)}
  },[result,lockedSeason,season,onEstimate,onSeasonChange]);
  const actual=observed?.key===historyKey ? observed.value : null;
  const busy=!suppliedReport && state==='loading';
  const failed=!suppliedReport && state==='error';
  return <section className="overflow-hidden rounded-2xl border border-emerald-200 bg-white shadow-sm" aria-labelledby="seasonal-heading">
    <header className="flex flex-wrap items-start justify-between gap-3 border-b border-emerald-100 bg-emerald-50/90 px-5 py-4">
      <div><p className="text-xs font-bold uppercase tracking-wider text-emerald-800">{t('মৌসুমি পরিকল্পনা','Seasonal planning')}</p>
        <h2 id="seasonal-heading" className="mt-1 text-xl font-bold text-slate-900">{compact?t('সম্ভাব্য মৌসুমি ফলন','Projected seasonal yield'):t('মৌসুমি ফলন','Seasonal Yield')}</h2>
        <p className="mt-1 text-xs text-slate-600">{compact?t('ফসল, জেলা ও মৌসুম অনুযায়ী হিসাব।','Estimate for selected crop, district and season.'):t('নিচের ফলন চার্টে ফসল ও জেলা বদলাতে পারবেন।','Change crop and district in the yield trend below.')}</p></div>
      <div className="flex flex-wrap items-center gap-2"><span className="rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-emerald-900 ring-1 ring-emerald-200">{crop} · {district}</span>
        <a href={crop.toLowerCase()==='jute'?'https://www.bamis.gov.bd/en/calendar/1/10/':'https://www.bamis.gov.bd/en/calendar'} target="_blank" rel="noreferrer" className="text-xs font-semibold text-emerald-800 underline">{t('সরকারি ফসল পঞ্জিকা (BAMIS)','Official crop calendar (BAMIS)')}</a></div>
    </header>
    <div className="space-y-3 px-5 py-4">
      {busy && <p role="status" className="text-slate-600">{t('মৌসুমি ফলন লোড হচ্ছে…','Loading seasonal forecast…')}</p>}
      {failed && <p role="status" className="text-slate-600">{t('এখন মৌসুমি ফলন পাওয়া যাচ্ছে না।','Seasonal forecast is not available right now.')}{' '}<button type="button" className="font-semibold text-emerald-800 underline" onClick={()=>setAttempt(n=>n+1)}>{t('আবার চেষ্টা করুন','Retry')}</button></p>}
      {data && !result && <p className="rounded-xl bg-slate-50 p-4 text-slate-700">{t('এই ফসল, জেলা ও মৌসুমের জন্য ডেটা নেই।','No seasonal data for this crop, district and season.')}</p>}
      {data && result && <>
        <div className="flex flex-wrap items-center gap-2">
          {lockedSeason ? <span className="text-sm font-semibold text-slate-800">{t('মৌসুম','Season')}: {result.season}</span> :
            <><label className="text-sm font-semibold text-slate-800" htmlFor="seasonal-season">{t('মৌসুম','Season')}</label>
              <select id="seasonal-season" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" value={result.season} onChange={e=>{setSeason(e.target.value);onSeasonChange?.(e.target.value)}}>
                {available.map(f=><option key={f.season}>{f.season}</option>)}
              </select></>}
          <span className="text-xs text-slate-600">{t('ফলন অনুমানের বছর','Estimate year')}: {result.year}</span>
        </div>
        <div className={compact?'grid gap-3':'grid gap-3 md:grid-cols-3'}>
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4"><p className="text-sm font-semibold text-emerald-900">{t('ব্যবহৃত ফলন অনুমান (পূর্বাভাস)','Selected yield estimate (forecast)')}</p>
            <p className="mt-1 text-3xl font-bold text-emerald-950">{result.yield_t_ha.toFixed(2)} <span className="text-sm font-semibold">t/ha</span></p>
            <p className="mt-1 text-xs text-emerald-900">{data.selected_model} · {t('যাচাইয়ের ভিত্তিতে নির্বাচিত পদ্ধতি','Method selected by validation')}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4"><p className="text-sm font-semibold text-slate-800">{t('প্রশিক্ষিত মডেলের অনুমান','Trained-model estimate')}</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{result.trained_yield_t_ha.toFixed(2)} <span className="text-sm font-semibold">t/ha</span></p><p className="mt-1 text-xs text-slate-600">{data.trained_model} · {result.year}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4"><p className="text-sm font-semibold text-slate-800">{t('সর্বশেষ প্রকৃত ঐতিহাসিক ফলন','Latest observed actual yield')}</p>
            {actual ? <><p className="mt-1 text-2xl font-bold text-slate-900">{actual.yield_t_ha.toFixed(2)} <span className="text-sm font-semibold">t/ha</span></p><p className="mt-1 text-xs text-slate-600">{actual.year} · {t('জেলার বার্ষিক রেকর্ড, রিপোর্টকৃত সব মৌসুমের জমি-ওজনযুক্ত গড়','District annual record, area-weighted across reported seasons')}{actual.seasonCount!==null?' ('+actual.seasonCount+')':''}</p></>:
              <p className="mt-2 text-xs text-slate-600">{t('ঐতিহাসিক প্রকৃত ফলন পাওয়া যাচ্ছে না।','Historical observation unavailable.')}</p>}
          </div>
        </div>
        <p className="text-xs leading-relaxed text-slate-600">{t('পূর্বাভাস বছরের প্রকৃত ফলন এখনো জানা নেই। মৌসুমি অনুমানে বর্তমান আবহাওয়া, বীজের জাত বা চাষ পদ্ধতি ব্যবহৃত হয়নি।','Actual yield for the forecast year is not yet known. Current weather, seed variety and cropping method are not inputs to this seasonal model.')}</p>
        <Link className="inline-flex min-h-11 items-center rounded-xl bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900" to={{
          pathname:'/market-profit',search:new URLSearchParams({crop,district,season:result.season,year:String(result.year),yield:String(result.yield_t_ha)}).toString(),
        }}>{t('এই ফলন দিয়ে লাভ হিসাব করুন','Use this yield to estimate profit')} <span aria-hidden="true" className="ml-2">→</span></Link>
        <details className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700">
          <summary className="cursor-pointer font-semibold text-slate-900">{t('মডেলের যাচাই','Model validation')}</summary>
          <p className="my-2">{t('ট্রেনিং','Training')}: {data.train_years.join('–')} ({data.train_rows}) · {t('টেস্ট','Test')}: {data.test_years.join('–')} ({data.test_rows}). {data.unmatched_test_rows} {t('রেকর্ডের জন্য আগের তথ্য ছিল না।','test records lacked matching prior history.')}</p>
          <div className="overflow-x-auto"><table className="min-w-60 text-left"><thead><tr><th scope="col">{t('মডেল','Model')}</th><th scope="col">MAE (t/ha)</th><th scope="col">RMSE (t/ha)</th></tr></thead>
            <tbody>{Object.entries(data.test_metrics).map(([name,score])=><tr key={name}><td className="py-1 pr-3">{name}</td><td>{score.mae.toFixed(3)}</td><td>{score.rmse.toFixed(3)}</td></tr>)}</tbody></table></div>
          <p className="mt-2">{t('কম MAE ভালো। ভবিষ্যতের অজানা আবহাওয়া ব্যবহার করা হয়নি। এই যাচাই ফসলের নিশ্চিত ফলন নয়।','Lower MAE is better. Unknown future weather was not used. Validation does not guarantee a particular farm yield.')}</p>
        </details>
      </>}
    </div>
  </section>;
}
