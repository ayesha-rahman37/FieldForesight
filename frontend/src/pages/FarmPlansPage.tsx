import { PlanningPageHeader } from '../components/layout/PlanningPageHeader';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import { useLanguage } from '../context/LanguageContext';
import { calculateProfit, minimumBreakEvenQuote, type ProfitInputs } from '../features/marketProfit';
import { ProfitLossGuidance, useProfitPresentation } from '../features/ProfitOutcome';

export type FarmPlan = {id: number; inputs: ProfitInputs; created_at: string};
const money = (value: number) => '৳' + value.toLocaleString('en-BD', {maximumFractionDigits: 2});

function FarmPlanCard({plan}: {plan: FarmPlan}) {
  const {t} = useLanguage();
  const {inputs} = plan;
  const result = calculateProfit(inputs);
  const outcome = useProfitPresentation(result.profit_bdt);
  return <article className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
    <h2 className="font-bold">{inputs.crop} · {inputs.season}</h2>
    <p>{inputs.district} · {inputs.hectares} ha · {inputs.yield_t_ha} t/ha</p>
    <p>{t('বিক্রয়দর','Selling quote')}: {money(inputs.price_bdt_kg)}/kg · {inputs.quote_date} · {inputs.source}</p>
    <p>{t('মোট খরচ','Total cost')}: {money(inputs.production_bdt + inputs.selling_bdt)}</p>
    <p>{t('মোট আয়','Gross revenue')}: {money(result.revenue_bdt)}</p>
    <p className={'font-bold ' + outcome.className}>{outcome.label}: {outcome.amount}</p>
    <p>{t('খরচ ওঠাতে ন্যূনতম দর','Break-even price')}: {result.break_even_bdt_kg === null ? t('ফলন শূন্য','No harvest') : money(minimumBreakEvenQuote(result.break_even_bdt_kg)!) + '/kg'}</p>
    <ProfitLossGuidance inputs={inputs} />
    <Link className="inline-flex font-semibold text-emerald-800 underline" to="/market-profit" state={{revise: inputs}}>
      {t('পরিকল্পনার কপি নিয়ে নতুন হিসাব করুন', 'Create a revised estimate')}
    </Link>
  </article>;
}
export function FarmPlansPage() {
  const { t } = useLanguage();
  const [plans, setPlans] = useState<FarmPlan[]>([]);
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    api.get<FarmPlan[]>('/api/farm-plans', {params: {offset}, signal: ctrl.signal})
      .then(({data}) => { setPlans(data); setState('ready'); })
      .catch(() => { if (!ctrl.signal.aborted) setState('error'); });
    return () => ctrl.abort();
  }, [offset, retry]);

  return <main className="min-h-screen bg-slate-50/70 px-4 py-7 sm:px-8">
    <div className="mx-auto max-w-6xl space-y-5">
      <PlanningPageHeader title={t('আমার খামার পরিকল্পনা', 'My Farm Plan')} description={t('সেভ করা পরিকল্পনা শুধু তোমার অ্যাকাউন্টে দেখা যাবে।', 'Your saved plans are private to your account.')} action={
          <Link className="inline-flex min-h-10 items-center rounded-xl bg-emerald-800 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-900" to="/market-profit">{t('নতুন পরিকল্পনা', 'New plan')}</Link>
        } />
      {state === 'loading' && <p role="status">{t('লোড হচ্ছে…','Loading plans…')}</p>}
      {state === 'error' && <p role="alert">{t('পরিকল্পনা লোড হয়নি।','Could not load plans.')} <button className="underline" onClick={() => {setState('loading');setRetry(n => n+1);}}>{t('আবার চেষ্টা করুন','Retry')}</button></p>}
      {state === 'ready' && plans.length === 0 && <p className="rounded-xl bg-white p-5">{t('এই পাতায় কোনো পরিকল্পনা নেই।','No plans on this page.')}</p>}
      {state === 'ready' && <div className="grid gap-4 sm:grid-cols-2">
        {plans.map(plan => <FarmPlanCard key={plan.id} plan={plan} />)}
      </div>}
      {state === 'ready' && <div className="flex gap-4">
        {offset > 0 && <button className="underline" onClick={() => {setOffset(n=>n-50);setState('loading');}}>{t('আগের পাতা','Previous')}</button>}
        {plans.length === 50 && <button className="underline" onClick={() => {setOffset(n=>n+50);setState('loading');}}>{t('পরের পাতা','Next')}</button>}
      </div>}
    </div>
  </main>;
}
