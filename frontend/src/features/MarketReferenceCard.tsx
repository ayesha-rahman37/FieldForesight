import { useState } from 'react';
import { useLanguage } from '../context/LanguageContext';
import { localDate } from './marketProfit';

import { series } from './marketReferenceData';

const dayMs = 86_400_000;
const mid = (point: {low: number; high: number}) => (point.low + point.high) / 2;

export function MarketReferenceCard({crop, district}: {crop: string; district: string}) {
  const {t} = useLanguage();
  const [showAll, setShowAll] = useState(false);
  const filter = crop.trim().toLowerCase();
  const related = series.filter(item => item.crop.toLowerCase() === filter || (filter === 'paddy' && item.crop === 'Rice'));
  const pool = showAll || !filter ? series : related;
  const districtFilter = district.trim().toLowerCase();
  const local = pool.filter(item => item.district.toLowerCase() === districtFilter);
  const visible = districtFilter && local.length ? local : pool;
  const today = localDate();
  return <section className="space-y-4 rounded-2xl border border-emerald-100 bg-white p-5 sm:p-7" aria-labelledby="market-ref-heading">
    <header>
      <h2 id="market-ref-heading" className="text-xl font-bold text-emerald-950">{t('তারিখসহ সরকারি বাজারদরের ইতিহাস', 'Dated Official Market Prices & Trends')}</h2>
      <p className="mt-1 text-sm text-slate-700">{t('যাচাই করা বুলেটিনের সংরক্ষিত দাম ও তুলনা। সাম্প্রতিক স্বয়ংক্রিয় আপডেট উপরে দেখুন। এগুলো খামারদর নয়।', 'Saved verified bulletin observations and comparisons. See the automated updates above for newer reports. These are not farmgate quotes.')}</p>
    </header>
    {districtFilter && !local.length && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{t('নির্বাচিত জেলার যাচাই করা দর নেই। অন্য এলাকার দর শুধু তুলনার জন্য।', 'No verified quote for the selected district. Other markets are shown for context only.')}</p>}
    {filter && !related.length && <p className="text-sm text-slate-700">{t('এই ফসলের যাচাই করা দর পাওয়া যায়নি।', 'No verified observation for this crop.')}</p>}
    {filter && <button type="button" className="font-semibold text-emerald-800 underline" onClick={() => setShowAll(value => !value)}>{showAll ? t('নির্বাচিত ফসল দেখুন', 'Show selected crop') : t('সব যাচাই করা দর দেখুন', 'See all verified prices')}</button>}
    <div className="grid gap-3 sm:grid-cols-2">
      {visible.map(item => {
        const [latest, previous] = [...item.prices].filter(point => point.date <= today).sort((a,b) => b.date.localeCompare(a.date));
        if (!latest) return null;
        const change = previous ? (mid(latest) / mid(previous) - 1) * 100 : null;
        const stale = (Date.parse(today) - Date.parse(latest.date)) / dayMs > 7;
        return <article key={item.id} className="space-y-1 rounded-xl border border-slate-200 p-3">
          <h3 className="font-semibold text-slate-900">{t(item.bn, item.product)}</h3>
          <p className="text-sm text-slate-700">{t(item.marketBn, item.market)} · {item.type === 'Retail' ? t('খুচরা','Retail') : item.type === 'Farmgate' ? t('খামারদর','Farmgate') : item.type === 'Harvest-time' ? t('ঐতিহাসিক ফসল কাটার সময়ের দর','Historical harvest-time price') : t('পাইকারি','Wholesale')} · {item.type === 'Harvest-time' ? t('অর্থবছর শেষ: ', 'FY ended: ') : ''}{latest.date}</p>
          <p className="font-bold text-emerald-900">৳{latest.low}{latest.high !== latest.low ? "–" + latest.high : ""} / {t('কেজি', 'kg')}</p>
          {change !== null && previous && <p className="text-sm text-slate-700">{t('দর-সীমার মাঝামাঝি দামের পরিবর্তন', 'Range midpoint change')}: {change > 0 ? '+' : ''}{change.toFixed(1)}% · {t('আগের প্রকাশিত দর', 'Previous report')}: ৳{previous.low}–{previous.high} ({previous.date})</p>}
          {stale && item.type !== "Harvest-time" && <p className="text-sm font-semibold text-amber-800">{t('৭ দিনের বেশি পুরোনো; বর্তমান দর নয়।', 'Over 7 days old; not a current price.')}</p>}
          <a className="text-sm font-semibold text-emerald-800 underline" href={latest.url} target="_blank" rel="noreferrer">{t('সরকারি উৎস', latest.source)}</a>
        </article>;
      })}
    </div>
    <p className="text-sm text-slate-700">{t('চাল ধান নয়, আর আটা গম নয়। নিচে নিজের পণ্যের আসল বিক্রয়দর লিখুন; রেফারেন্স দর নিজে থেকে বসবে না।', 'Milled rice is not paddy, and flour is not raw wheat. Enter a buyer quote for your actual product below. Reference prices never autofill the calculator.')}</p>
  </section>;
}
