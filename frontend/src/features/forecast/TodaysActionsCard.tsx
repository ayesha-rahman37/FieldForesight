import React, { useCallback, useEffect, useState } from 'react';
import { ListChecks, AlertCircle, CalendarPlus } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import { fetchDailyActions, type DailyActionsResponse } from '../../api/dailyActions';
import { getApiErrorMessage } from '../../api/apiError';
import { fetchCropPlans } from '../../api/dataOwnership';

interface TodaysActionsCardProps {
  planId?: number | null;
  crop?: string;
  region?: string;
  variety?: string;
  season?: string;
}

export const TodaysActionsCard: React.FC<TodaysActionsCardProps> = ({
  planId,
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

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      let resolvedPlanId = planId ?? null;
      if (!resolvedPlanId) {
        const { plans } = await fetchCropPlans(true);
        const wantedCrop = (crop || '').toLowerCase();
        const wantedDistrict = (region || '').toLowerCase();
        const wantedVariety = (variety || '').toLowerCase();
        const wantedSeason = (season || '').toLowerCase();
        const matching = plans.filter(
          (p) =>
            p.crop.toLowerCase() === wantedCrop &&
            p.district.toLowerCase() === wantedDistrict &&
            (!wantedSeason || (p.season || '').toLowerCase() === wantedSeason),
        );
        const exact =
          matching.find((p) => p.variety_code.toLowerCase() === wantedVariety) ||
          matching[0];
        resolvedPlanId = exact?.id ?? null;
      }

      if (!resolvedPlanId) {
        setNoPlan(true);
        setData(null);
        return;
      }
      setNoPlan(false);
      const res = await fetchDailyActions(resolvedPlanId);
      setData(res);
    } catch (err) {
      setError(getApiErrorMessage(err, t('পরামর্শ লোড করা যায়নি', 'Failed to load actions')));
    } finally {
      setLoading(false);
    }
  }, [planId, crop, region, variety, season]);

  useEffect(() => {
    void load();
  }, [load]);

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
            onClick={() => void load()}
            className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
          >
            {t('আবার চেষ্টা করুন', 'Try again')}
          </button>
        </div>
      ) : noPlan ? (
        <div className="text-center py-3">
          <p className="text-xs text-black leading-relaxed">
            {t('পরামর্শ পেতে বপনের তারিখ যোগ করুন', 'Add your sowing date to get advice')}
          </p>
          <button
            type="button"
            onClick={focusSowingDate}
            className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-emerald-800 bg-emerald-50 border border-emerald-200 hover:bg-emerald-100 transition cursor-pointer"
          >
            <CalendarPlus className="w-3.5 h-3.5" />
            {t('বপনের তারিখ দিন', 'Add sowing date')}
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
          {inputActions.length === 0 && postHarvestActions.length === 0 && goodToKnowActions.length === 0 && !data.message_bn && (
            <p className="text-xs text-black text-center py-2">
              {t('এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই', 'No specific advice at the moment')}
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
