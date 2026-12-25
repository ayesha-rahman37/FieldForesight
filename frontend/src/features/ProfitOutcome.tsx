import { useLanguage } from '../context/LanguageContext';
import { getLossReview, getProfitOutcome, type ProfitInputs } from './marketProfit';

const bdMoney = (value: number) => '৳' + value.toLocaleString('en-BD', {maximumFractionDigits: 2});

/** Color is supplemental: both label and sign are always explicit. */
export function useProfitPresentation(profit: number) {
  const {t} = useLanguage();
  const {outcome, amount_bdt} = getProfitOutcome(profit);
  if (outcome === 'profit') return {
    label: t('আনুমানিক লাভ', 'Estimated Profit'), amount: '+' + bdMoney(amount_bdt), className: 'text-emerald-800',
  };
  if (outcome === 'loss') return {
    label: t('আনুমানিক লোকসান', 'Estimated Loss'), amount: '-' + bdMoney(amount_bdt), className: 'text-red-700',
  };
  return {
    label: t('লাভ বা লোকসান নেই (খরচ উঠেছে)', 'Break-even (no profit or loss)'), amount: bdMoney(0), className: 'text-slate-800',
  };
}

/** This is arithmetic planning guidance, not a guaranteed price, yield, or farm recommendation. */
export function ProfitLossGuidance({inputs}: {inputs: ProfitInputs}) {
  const {t} = useLanguage();
  const review = getLossReview(inputs);
  if (!review) return null;
  return <aside className="space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
    <h3 className="font-semibold">{t('লোকসান কমাতে হিসাব মিলিয়ে নিন', 'Review your loss before committing')}</h3>
    <p>{t('এই অনুমানে আয় থেকে খরচ ' + bdMoney(review.shortfall_bdt) + ' বেশি।', 'In this estimate, total costs exceed sales by ' + bdMoney(review.shortfall_bdt) + '.')}</p>
    {review.minimum_quote_bdt_kg === null ? <p>{t('ফলন শূন্য হলে কোনো বিক্রয়দরেই খরচ উঠবে না। বাস্তবসম্মত ফলন অনুমান ও খরচ আবার যাচাই করুন।', 'With zero expected harvest, no selling price can recover costs. Recheck realistic yield and costs.')}</p>
      : <p>{t('একই ফলন ও খরচে খরচ ওঠাতে কেজিপ্রতি ন্যূনতম দর', 'At the same yield and costs, break-even requires at least')} <strong>{bdMoney(review.minimum_quote_bdt_kg)}/kg</strong>{t('।', '.')}</p>}
    <p>{t('বর্তমান সম্ভাব্য বিক্রিতে খরচ উঠতে মোট খরচের সর্বোচ্চ সীমা', 'At the current expected sales, the break-even total cost ceiling is')} <strong>{bdMoney(review.maximum_total_cost_bdt)}</strong>{t('।', '.')}</p>
    <p>{t('ক্রেতার বাস্তব দর, সম্ভাব্য ফলন ও খরচ যাচাই করে নতুন হিসাব করুন। প্রয়োজনীয় সেচ, সার বা নিরাপত্তার খরচ কমাবেন না; লাভ নিশ্চিত নয়।', 'Recheck the buyer’s actual quote, realistic yield and costs, then revise the estimate. Do not cut essential irrigation, nutrition, or safety costs. Profit is not guaranteed.')}</p>
  </aside>;
}