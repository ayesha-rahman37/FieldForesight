import React, { useCallback, useEffect, useState } from 'react';
import { ListChecks, AlertCircle, CalendarPlus } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import { fetchDailyActions, type DailyActionsResponse } from '../../api/dailyActions';
import { getApiErrorMessage } from '../../api/apiError';
import { GeneralCropGuidanceCard } from './GeneralCropGuidanceCard';
import { fetchCropPlans, type CropPlanResponse } from '../../api/dataOwnership';

interface TodaysActionsCardProps {
  savedPlan?: CropPlanResponse | null;
  crop?: string;
  region?: string;
  variety?: string;
  season?: string;
}

export const TodaysActionsCard: React.FC<TodaysActionsCardProps> = ({
  savedPlan,
  crop,
  region,
  variety,
  season,
}) => {
  const { t } = useLanguage();
  const [data, setData] = useState<DailyActionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [noPlan, setNoPlan] = useState(false);

  const [attempt, setAttempt] = useState(0);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const norm = (value?: string | null) => (value || '').trim().toLowerCase();
      const matches = (p: CropPlanResponse) =>
        p.is_active && !p.harvested_at &&
        norm(p.crop) === norm(crop) && norm(p.district) === norm(region) &&
        (!variety || norm(p.variety_code) === norm(variety)) &&
        (!season || norm(p.season) === norm(season));
      let resolvedPlanId = savedPlan && matches(savedPlan) ? savedPlan.id : null;
      if (!resolvedPlanId) {
        const { plans } = await fetchCropPlans(true);
        if (signal?.aborted) return;
        resolvedPlanId = plans.find(matches)?.id ?? null;
      }

      if (!resolvedPlanId) {
        setNoPlan(true);
        setData(null);
        return;
      }
      setNoPlan(false);
      const res = await fetchDailyActions(resolvedPlanId);
      if (!signal?.aborted) setData(res);
    } catch (err) {
      if (!signal?.aborted) setError(getApiErrorMessage(err, t('পরামর্শ লোড করা যায়নি', 'Failed to load actions')));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [savedPlan, crop, region, variety, season, t]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, attempt]);

  const focusSowingDate = () => {
    const el = document.getElementById('sowing-date-input');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.focus({ preventScroll: true });
    }
  };

  const isMain = (a: NonNullable<typeof data>['actions'][number]) => a.section !== 'good_to_know';
  const inputActions = data?.actions.filter((a) => a.category === 'input_waste' && isMain(a)) || [];
  const postHarvestActions = data?.actions.filter((a) => a.category === 'post_harvest' && isMain(a)) || [];
  const goodToKnowActions = data?.actions.filter((a) => a.section === 'good_to_know') || [];

  const renderGroup = (
    labelBn: string,
    labelEn: string,
    items: NonNullable<typeof data>['actions'],
  ) => {
    if (items.length === 0) return null;
    return (
      <div>
        {(labelBn || labelEn) && (
          <h4 className="text-[11px] font-bold text-black mb-2">
            {t(labelBn, labelEn)}
          </h4>
        )}
        <div className="space-y-2">
          {items.map((action) => (
            <div
              key={action.id}
              className="p-3 rounded-xl border border-emerald-100 bg-emerald-50/40"
            >
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-bold text-black">
                  {t(action.title_bn || '', action.title_en || '')}
                </span>
                {!action.verified && (
                  <span className="px-1.5 py-0.5 rounded bg-amber-100 border border-amber-200 text-amber-800 text-[9px] font-bold whitespace-nowrap">
                    {t('যাচাই হয়নি', 'Not verified')}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-black leading-relaxed mt-1">
                {t(action.advice_bn || '', action.advice_en || '')}
              </p>
              {(action.why_bn || action.why_en) && (
                <p className="text-[10px] text-black mt-1">
                  {t(action.why_bn || '', action.why_en || '')}
                </p>
              )}
              {action.source_doc && (
                <p className="text-[9px] text-black mt-1 break-words">{action.source_doc}</p>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  };

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs">
      <div className="flex items-center gap-2 mb-3">
        <ListChecks className="w-4 h-4 text-emerald-700" />
        <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-black">
          {t('আজকের করণীয়', "Today's Actions")}
        </h3>
      </div>

      {loading ? (
        <div className="space-y-2 animate-pulse">
          <div className="h-14 bg-slate-100 rounded-xl" />
          <div className="h-14 bg-slate-100 rounded-xl" />
        </div>
      ) : error ? (
        <div className="text-center py-4">
          <AlertCircle className="w-8 h-8 text-slate-300 mx-auto mb-2" />
          <p className="text-[11px] text-rose-600 mb-2">{error}</p>
          <button
            type="button"
            onClick={() => setAttempt(n => n + 1)}
            className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
          >
            {t('আবার চেষ্টা করুন', 'Try again')}
          </button>
        </div>
      ) : noPlan ? (
        <div className="text-center py-3">
          <p className="text-xs text-black leading-relaxed">
            {t('এই ফসল, জেলা, মৌসুম ও জাতের জন্য সক্রিয় পরিকল্পনা পাওয়া যায়নি। বপনের তারিখ দিয়ে ফসল পরিকল্পনা সংরক্ষণ করুন।', 'No active plan matches this crop, district, season and variety. Enter the sowing date and select Save Crop Plan.')}
          </p>
          <button
            type="button"
            onClick={focusSowingDate}
            className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-emerald-800 bg-emerald-50 border border-emerald-200 hover:bg-emerald-100 transition cursor-pointer"
          >
            <CalendarPlus className="w-3.5 h-3.5" />
            {t('ফসল পরিকল্পনায় যান', 'Go to crop plan')}
          </button>
        </div>
      ) : data ? (
        <div className="space-y-4">
          {data.message_bn && (
            <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              {t(data.message_bn, data.message_en || '')}
            </p>
          )}
          {renderGroup(
            'ইনপুট বাঁচান (সার, সেচ, স্প্রে)',
            'Save inputs (fertilizer, irrigation, spraying)',
            inputActions,
          )}
          {renderGroup(
            'ফসল তোলার পর ক্ষতি কমান (কাটা, শুকানো, সংরক্ষণ)',
            'Reduce post-harvest loss (harvest, drying, storage)',
            postHarvestActions,
          )}
          {goodToKnowActions.length > 0 && (
            <details className="group">
              <summary className="text-[11px] font-bold text-black cursor-pointer select-none">
                {t('জেনে রাখুন', 'Good to know')}
              </summary>
              <div className="mt-2">
                {renderGroup('', '', goodToKnowActions)}
              </div>
            </details>
          )}
          {data.general_guidance && <GeneralCropGuidanceCard guidance={data.general_guidance} />}
          {inputActions.length === 0 && postHarvestActions.length === 0 && goodToKnowActions.length === 0 && !data.message_bn && !data.general_guidance && (
            <p className="text-xs text-black text-center py-2">
              {t('আজকের জন্য কোনো নিয়ম মেলেনি', 'No action matched for today')}
            </p>
          )}
        </div>
      ) : null}

      <p className="mt-3 pt-3 border-t border-slate-100 text-[10px] text-black leading-snug">
        {t(
          'পূর্বাভাস নিশ্চিত নয়। স্থানীয় কৃষি কর্মকর্তার পরামর্শ নিন।',
          'Forecast is not certain. Please take advice from your local agriculture officer.',
        )}
      </p>
    </div>
  );
};
