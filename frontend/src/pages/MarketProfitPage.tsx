import { PlanningPageHeader } from '../components/layout/PlanningPageHeader';
import { MarketReferenceCard } from '../features/MarketReferenceCard';
import { CurrentMarketFeed } from './AgriUpdatesPage'
import { useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import api from '../api/client';
import { useLanguage } from '../context/LanguageContext';
import { calculateProfit, localDate, minimumBreakEvenQuote, type ProfitInputs } from '../features/marketProfit';
import { ProfitLossGuidance, useProfitPresentation } from '../features/ProfitOutcome';

const inputClass = 'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900';
const box = 'rounded-2xl border border-emerald-100 bg-white p-5 sm:p-7';
const format = (value: number) => value.toLocaleString('en-BD', {maximumFractionDigits: 2});
export function MarketProfitPage() {
  const {t} = useLanguage();
  const [query] = useSearchParams();
  const revision: ProfitInputs | undefined = useLocation().state?.revise;
  const [fields, setFields] = useState({
    crop: revision?.crop ?? query.get('crop') ?? '', district: revision?.district ?? query.get('district') ?? '', season: revision?.season ?? query.get('season') ?? '',
    yieldValue: String(revision?.yield_t_ha ?? query.get('yield') ?? ''), hectares: String(revision?.hectares ?? ''), price: String(revision?.price_bdt_kg ?? ''), production: String(revision?.production_bdt ?? ''), selling: String(revision?.selling_bdt ?? ''),
    quoteDate: revision?.quote_date ?? '', source: revision?.source ?? '',
  });
  const [estimate, setEstimate] = useState<ProfitInputs>();
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const save = async () => {
    if (!estimate || saveState === 'saving' || saveState === 'saved') return;
    setSaveState('saving');
    try {
      await api.post('/api/farm-plans', estimate);
      setSaveState('saved');
    } catch {
      setSaveState('error');
    }
  };
  const set = (key: keyof typeof fields, value: string) => {
    setFields(prev => ({...prev, [key]: value})); setEstimate(undefined); setSaveState('idle');
  };
  const amounts = estimate && calculateProfit(estimate);
  const outcome = useProfitPresentation(amounts?.profit_bdt ?? 0);
  return <main className="min-h-screen bg-slate-50/70 p-4 sm:p-8">
    <div className="mx-auto max-w-6xl space-y-5">
      <PlanningPageHeader title={t('বাজারদর ও লাভ', 'Market & Profit')} description={t('বিক্রির কোট, সম্ভাব্য ফলন ও খরচ দিয়ে লাভের আনুমানিক হিসাব করুন।', 'Estimate profit from your own selling quote, expected yield, and costs.')} />
        <CurrentMarketFeed crop={fields.crop} district={fields.district} />
      <MarketReferenceCard crop={fields.crop} district={fields.district} />
      <form className={box + ' space-y-4'} onSubmit={event => {
        event.preventDefault();
        setSaveState('idle');
        setEstimate({crop: fields.crop.trim(), district: fields.district.trim(), season: fields.season.trim(),
          hectares: Number(fields.hectares), yield_t_ha: Number(fields.yieldValue), price_bdt_kg: Number(fields.price),
          production_bdt: Number(fields.production), selling_bdt: Number(fields.selling),
          quote_date: fields.quoteDate, source: fields.source.trim()});
      }}>
        <h2 className="text-xl font-bold text-emerald-950">{t("নিজের বিক্রয়দরে লাভের হিসাব", "Estimate profit from your own selling price")}</h2>
        {revision && <p className="text-sm text-slate-700">{t('এটি আগের পরিকল্পনার কপি। নতুন দর ও খরচ যাচাই করুন; আগের পরিকল্পনা বদলাবে না।', 'This is a copy of your saved plan. Verify the new quote and costs; your previous plan will stay unchanged.')}</p>}
        <fieldset disabled={saveState === "saving"} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <label>{t('ফসল','Crop')}<input className={inputClass} required maxLength={100} value={fields.crop} onChange={e => set('crop',e.target.value)} /></label>
          <label>{t('জেলা','District')}<input className={inputClass} required maxLength={100} value={fields.district} onChange={e => set('district',e.target.value)} /></label>
          <label>{t('মৌসুম','Season')}<input className={inputClass} required maxLength={50} value={fields.season} onChange={e => set('season',e.target.value)} /></label>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          {([
            ['hectares', t('জমি (হেক্টর)','Land area (ha)'), '0.001', '0.001', '100000'],
            ['yieldValue', t('সম্ভাব্য ফলন (টন/হেক্টর)','Expected yield (t/ha)'), '0', '0.001', '1000'],
            ['price', t('বিক্রয়দর (৳/কেজি)','Selling price (BDT/kg)'), '0.01', '0.01', '100000'],
            ['production', t('মোট উৎপাদন খরচ (৳)','Total production cost (BDT)'), '0', '0.01', '1000000000000'],
            ['selling', t('মোট পরিবহন ও বিক্রি খরচ (৳)','Total transport and selling cost (BDT)'), '0', '0.01', '1000000000000'],
          ] as const).map(([key, label, min, step, max]) => <label key={key}>{label}
            <input className={inputClass} type="number" required min={min} step={step} max={max} value={fields[key]} onChange={e => set(key,e.target.value)} />
          </label>)}
          <label>{t('দরের তারিখ','Quote date')}<input className={inputClass} type="date" required max={localDate()} value={fields.quoteDate} onChange={e => set('quoteDate',e.target.value)} /></label>
          <label className="sm:col-span-2">{t('দরের উৎস বা বাজার','Quote source or market')}
            <input className={inputClass} required minLength={2} maxLength={160} value={fields.source} onChange={e => set('source',e.target.value)} placeholder={t('যেমন: স্থানীয় মিলের ধানের দর','e.g. Local mill’s paddy quote')} />
          </label>
        </div>
        <p className="text-sm text-slate-700">{t('দর নিজে লিখুন, এটি লাইভ ফিড নয়। ধানের হিসাবে খুচরা চালের দর ব্যবহার করবেন না।','Enter your quote manually. This is not a live feed. For paddy, do not use the retail price of milled rice.')} {' '}
          <a className="font-semibold underline text-emerald-800" href="https://market.dam.gov.bd/" target="_blank" rel="noreferrer">{t('সরকারি বাজারদর দেখুন','Check official market reports')}</a>
        </p>
        <button className="rounded-lg bg-emerald-800 px-5 py-2.5 font-semibold text-white" type="submit">{t('লাভ হিসাব করুন','Calculate profit')}</button>
        </fieldset>
      </form>
      {amounts && estimate && <section className={box + ' space-y-3'} aria-live="polite">
        <h2 className="text-lg font-bold">{t('আনুমানিক হিসাব','Estimated result')}</h2>
        <p className="text-sm text-slate-600">{estimate.quote_date} · {estimate.source}</p>
        <dl className="grid gap-3 sm:grid-cols-2">
          <div><dt>{t('মোট ফসল','Total harvest')}</dt><dd className="font-bold">{format(amounts.harvest_kg)} kg</dd></div>
          <div><dt>{t('মোট আয়','Gross revenue')}</dt><dd className="font-bold">৳{format(amounts.revenue_bdt)}</dd></div>
          <div className={outcome.className}><dt className="font-semibold">{outcome.label}</dt><dd className="text-xl font-bold">{outcome.amount}</dd></div>
          <div><dt>{t('খরচ ওঠাতে ন্যূনতম দর','Break-even price')}</dt><dd className="font-bold">{amounts.break_even_bdt_kg === null ? t('ফলন শূন্য','No harvest') : '৳' + format(minimumBreakEvenQuote(amounts.break_even_bdt_kg)!) + '/kg'}</dd></div>
        </dl>
        <ProfitLossGuidance inputs={estimate} />
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => void save()} disabled={saveState === 'saving' || saveState === 'saved'}
            className="rounded-lg bg-emerald-800 px-4 py-2 font-semibold text-white disabled:opacity-60">
            {saveState === 'saved' ? t('সেভ হয়েছে','Saved') : saveState === 'saving' ? t('সেভ হচ্ছে…','Saving…') : t('আমার পরিকল্পনায় সেভ করুন','Save to My Farm Plan')}
          </button>
          <Link className="font-semibold text-emerald-800 underline" to="/farm-plans">{t('আমার পরিকল্পনা দেখুন','View My Farm Plan')}</Link>
        </div>
        {saveState === 'error' && <p role="alert" className="text-red-700">{t('সেভ হয়নি। ইনপুট চেক করে আবার চেষ্টা করুন।','Could not save. Check your inputs and retry.')}</p>}
      </section>}
    </div>
  </main>;
}
