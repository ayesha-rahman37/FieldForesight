import React, { useEffect, useId, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import {
  AlertTriangle,
  ClipboardCheck,
  AlertCircle,
} from 'lucide-react';
import api from '../../api/client';
import { type RiskLevel } from '../advisory/RiskLevelBadge';
import { type RiskAlertItem } from '../advisory/WarningCards';
import { ErrorState } from '../../components/common/ErrorState';
import { GeneralCropGuidanceCard, type GeneralCropGuidance } from './GeneralCropGuidanceCard';
import { AdvisoryListenButton } from '../advisory/AdvisoryListenButton';
import { prepareAdvisoryDisplay, type AdvisoryRuleDisplay } from './advisoryDisplay';

interface AdvisoryRisksCardProps {
  crop: string;
  region: string;
  season?: string;
  yieldVal: number;
  variety?: string;
  predictionId?: number | null;
  lowerBound?: number;
  upperBound?: number;
  rainfallAdj?: number;
  tempAdj?: number;
  warningCount?: number;
}

interface AdvisoryResponse {
  id?: number;
  crop: string;
  region: string;
  variety: string;
  predicted_yield: number;
  risk_level: RiskLevel;
  risk_score: number;
  advisory_text: string;
  action_items: string[];
  precaution_alert?: string;
  warning_alerts?: RiskAlertItem[];
  general_guidance?: GeneralCropGuidance | null;
  rulebook_advice_en?: string[];
  llm_provider: string;
  llm_model?: string;
  source?: 'llm' | 'rule_engine' | string;
  provider?: string;
  model?: string;
  is_fallback?: boolean;
  verified?: boolean;
  advisory_rule_items?: AdvisoryRuleDisplay[];
}

export const AdvisoryRisksCard: React.FC<AdvisoryRisksCardProps> = ({
  crop,
  region,
  season,
  yieldVal,
  variety = 'HYV',
  predictionId,
  lowerBound,
  upperBound,
  rainfallAdj = 0,
  tempAdj = 0,
  warningCount,
}) => {
  const { t } = useLanguage();
  const actionListId = useId();
  const [advisory, setAdvisory] = useState<AdvisoryResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<boolean>(false);
  const [completedItems, setCompletedItems] = useState<Record<number, boolean>>({});

  const loadData = async () => {
    setLoading(true);
    setError(false);
    setCompletedItems({});
    try {
      const res = await api.post<AdvisoryResponse>('/api/advisory/generate', {
        crop,
        region,
        season,
        variety,
        predicted_yield: yieldVal,
        lower_bound: lowerBound,
        upper_bound: upperBound,
        prediction_id: predictionId || undefined,
        rainfall_adjustment_percent: rainfallAdj,
        temperature_adjustment_percent: tempAdj * 10,
      });
      setAdvisory(res.data);
    } catch {
      try {
        const getRes = await api.get<AdvisoryResponse>('/api/advisory/generate', {
          params: {
            crop,
            region,
            season,
            variety,
            yield: yieldVal,
            prediction_id: predictionId || undefined,
          },
        });
        setAdvisory(getRes.data);
      } catch {
        setError(true);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [crop, region, season, yieldVal, variety, predictionId, rainfallAdj, tempAdj]);

  const toggleActionItem = (index: number) => {
    setCompletedItems((prev) => ({
      ...prev,
      [index]: !prev[index],
    }));
  };

  const riskLevel = advisory?.risk_level ?? null;
  const display = prepareAdvisoryDisplay(
    advisory?.advisory_text ?? '',
    advisory?.action_items ?? [],
    advisory?.advisory_rule_items ?? [],
    advisory?.precaution_alert || advisory?.warning_alerts?.[0]?.action_bn,
  );
  const { actionItems, summaryLines, ruleOnlyItems, precautionText } = display;
  const doneCount = actionItems.filter((_, index) => completedItems[index]).length;

  // Real provenance of the advisory text (falls back to legacy fields for old
  // cached responses).
  const advisorySource =
    advisory?.source ??
    (advisory?.llm_provider === 'groq' || advisory?.llm_provider === 'gemini' ? 'llm' : 'rule_engine');
  const advisoryProvider = advisory?.provider ?? advisory?.llm_provider ?? 'rule_engine';
  const isAiAdvisory = advisorySource === 'llm';
  const advisoryBadge = advisory?.general_guidance ? 'DAE / BAMIS' : isAiAdvisory
    ? `AI (${advisoryProvider})`
    : advisory?.verified
    ? 'BARC Expert Rule'
    : 'Rule-based advice';
  const isFallback = advisory?.is_fallback ?? !isAiAdvisory;

  const riskBadgeStyle =
    riskLevel === 'high'
      ? 'bg-red-50 border-red-200 text-red-700'
      : riskLevel === 'low'
      ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
      : 'bg-amber-50 border-amber-200 text-amber-800';

  const riskDotColor =
    riskLevel === 'high'
      ? 'bg-red-500'
      : riskLevel === 'low'
      ? 'bg-emerald-500'
      : 'bg-amber-500';

  const renderProvenance = (item: AdvisoryRuleDisplay) => (
    <>
      {item.rule_ids.map((rid) => (
        <span key={rid} className="inline-block px-1.5 py-0.5 mx-0.5 rounded bg-emerald-100 border border-emerald-300 text-emerald-900 text-[10px] font-bold align-middle">
          {rid}
        </span>
      ))}
      {item.sources && item.sources.length > 0 && (
        <span className="text-slate-500">
          {' — '}
          {item.sources.map((src, si) => (
            <span key={si}>
              {si > 0 ? '; ' : ''}
              {src.url ? (
                <a href={src.url} target="_blank" rel="noreferrer" className="underline">{src.name}</a>
              ) : src.name}
            </span>
          ))}
        </span>
      )}{' '}
      <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-bold align-middle ${item.verified ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-600'}`}>
        {item.verified ? t('যাচাইকৃত', 'Verified') : t('বিশেষজ্ঞ যাচাই হয়নি', 'Not expert-verified')}
      </span>
    </>
  );

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
      {/* Header */}
      <div className="flex items-center gap-2">
        <AlertTriangle className="w-4 h-4 text-amber-600" />
        <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-800">
          {t('????? ????????? ? ????? ???????', 'RISK EVALUATION & ADVISORY')}
        </h3>
      </div>

      {/* Risk & Warning Pills Row (only once real advisory data loaded) */}
      {advisory && riskLevel && (
      <div className="mt-2.5 mb-4 flex items-center gap-2 flex-wrap">
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase border ${riskBadgeStyle}`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${riskDotColor}`} />
          {riskLevel.toUpperCase()} RISK
        </span>

        {warningCount !== undefined && warningCount > 0 ? <button
          type="button"
          onClick={() => {
            const section = document.getElementById("field-warnings-section");
            section?.scrollIntoView({ block: "start" });
            section?.focus({ preventScroll: true });
          }}
          className="px-2.5 py-0.5 rounded-md bg-slate-100 hover:bg-slate-200/70 border border-slate-200 text-slate-600 text-[11px] font-semibold transition inline-flex items-center gap-1 cursor-pointer"
          title={t('??????? ??????? ?????', 'View warnings on the right')}
        >
          <span>{t(`${warningCount}?? ???????`, `${warningCount} ${warningCount === 1 ? 'Warning' : 'Warnings'}`)}</span>
          <span className="text-[10px] text-slate-400"></span>
        </button> : warningCount === 0 ? <span className="text-[11px] text-slate-600">{t("???? ??????? ???", "No warnings")}</span> : null}
      </div>
      )}

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="h-28 bg-slate-100 rounded-xl" />
          <div className="h-12 bg-slate-100 rounded-xl" />
          <div className="h-12 bg-slate-100 rounded-xl" />
        </div>
      ) : error || !advisory ? (
        <ErrorState
          featureName={t('???? ??????? ? ?????', 'Advisory and Risk')}
          onRetry={() => void loadData()}
        />
      ) : (
        <>
          {isFallback && !advisory.general_guidance && (
            <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-800">
              {t(
                '???????????? ??????? ?????? ??????',
                'Showing rule-based advice.'
              )}
            </div>
          )}
          {/* Green Tinted Agricultural Advisory Box */}
          <div className="bg-emerald-50/55 border border-emerald-200/90 rounded-xl p-4">
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 rounded-lg bg-[#047857] text-white flex items-center justify-center shrink-0 mt-0.5 shadow-xs">
                <ClipboardCheck className="w-4 h-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <h4 className="text-xs font-bold text-slate-900">
                    {t('???? ??????? ? ??????', 'Agricultural Advisory & Actions')}
                  </h4>
                  <span className="px-2 py-0.5 rounded bg-emerald-100 border border-emerald-300/80 text-emerald-900 text-[10px] font-bold">
                    {advisoryBadge}
                  </span>
                </div>
                {advisory.general_guidance ? (
                  <div className="mt-2">
                    <GeneralCropGuidanceCard guidance={advisory.general_guidance} />
                  </div>
                ) : summaryLines.length > 0 ? (
                  <div className="text-xs text-slate-700 leading-relaxed mt-1.5 font-medium space-y-1">
                    {summaryLines.map((line) => <p key={line}>{line}</p>)}
                  </div>
                ) : actionItems.length > 0 ? (
                  <p className="text-xs text-slate-700 leading-relaxed mt-1.5">
                    {t('নিচের করণীয় তালিকায় পরামর্শ ও উৎস দেখুন।', 'Review the guidance and sources in the checklist below.')}
                  </p>
                ) : null}
                {ruleOnlyItems.length > 0 && (
                  <div className="mt-2 space-y-1.5">
                    {ruleOnlyItems.map((item, idx) => (
                      <div key={idx} className="text-[11px] leading-relaxed">
                        <span className={item.kind === 'dont' ? 'text-red-700 font-bold' : 'text-emerald-800 font-bold'}>
                          {item.kind === 'dont' ? '✗ ' : '✓ '}
                        </span>
                        <span className="text-slate-800">{item.text}</span>{' '}
                        {renderProvenance(item)}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="mt-3.5 pt-2.5 border-t border-emerald-200/60 flex items-center justify-between gap-2 flex-wrap">
              <AdvisoryListenButton
                advisoryText={advisory.general_guidance?.text_bn ?? [...summaryLines, ...ruleOnlyItems.map((item) => item.text), precautionText].filter(Boolean).join('\n')}
                actionItems={actionItems}
                englishAdvice={advisory.general_guidance ? [advisory.general_guidance.text_en] : advisory.rulebook_advice_en}
                englishFromRulebook={!advisory.general_guidance}
                compact
              />
            </div>
          </div>

          {/* Farmer Action Checklist */}
          {actionItems.length > 0 && (
            <div className="mt-5">
              <div className="flex items-center justify-between mb-2.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-700">
                  {t('?????? ?????? ??????', 'FARMER ACTION CHECKLIST')}
                </span>
                <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
                  {doneCount} / {actionItems.length} done
                </span>
              </div>

              <div className="space-y-2">
                {actionItems.map((item, idx) => {
                  const isChecked = !!completedItems[idx];
                  return (
                    <div
                      key={idx}
                      className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
                        isChecked
                          ? 'bg-emerald-50/50 border-emerald-200 text-emerald-900'
                          : 'bg-white hover:border-slate-300 border-slate-200 text-slate-800'
                      }`}
                    >
                      <input
                        type="checkbox"
                        id={`${actionListId}-${idx}`}
                        checked={isChecked}
                        onChange={() => toggleActionItem(idx)}
                        className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 cursor-pointer"
                      />
                      <div className="flex-1 min-w-0">
                        <label
                          htmlFor={`${actionListId}-${idx}`}
                          className={`block cursor-pointer text-xs leading-relaxed ${
                            isChecked ? 'line-through text-slate-400' : 'text-slate-700 font-medium'
                          }`}
                        >
                          {item}
                        </label>
                        {display.rulesForAction(item).map((rule, ruleIndex) => (
                          <div key={ruleIndex} className="mt-1 text-[11px] leading-relaxed">
                            {renderProvenance(rule)}
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Show only actual precaution text; general guidance is not a warning. */}
          {precautionText && <div className="mt-4 p-3 rounded-xl bg-amber-50/90 border border-amber-300/90 flex items-center gap-2 text-xs text-amber-950">
            <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
            <span className="leading-snug">
              <strong className="font-bold">???????: </strong>
              <span>{precautionText.replace(/^???????:\s*/, '')}</span>
            </span>
          </div>}
        </>
      )}
    </div>
  );
};
