import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import {
  AlertTriangle,
  Bug,
  Droplets,
  CloudRain,
  TrendingDown,
  Info,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
} from 'lucide-react';
import api from '../../api/client';
import { ErrorState } from '../../components/common/ErrorState';

export interface RiskAlertItem {
  id: string;
  category: string;
  level: 'high' | 'medium' | 'low';
  title: string;
  title_bn?: string;
  title_en?: string;
  description: string;
  description_bn?: string;
  description_en?: string;
  action_bn?: string;
  action_en?: string;
  verified?: boolean;
  source_doc?: string;
}

export type RiskAlert = RiskAlertItem;

const SEVERITY_RANK: Record<RiskAlertItem['level'], number> = {
  high: 0,
  medium: 1,
  low: 2,
};

/** Sort alerts by severity, highest first (stable for equal levels). */
export const sortAlertsBySeverity = (items: RiskAlertItem[]): RiskAlertItem[] =>
  [...items].sort((a, b) => SEVERITY_RANK[a.level] - SEVERITY_RANK[b.level]);

export function useFieldWarnings(params: {
  crop: string; region: string; season?: string; variety?: string; yieldVal: number;
}, enabled: boolean) {
  const { crop, region, season, variety, yieldVal } = params;
  const key = JSON.stringify([crop, region, season, variety, yieldVal]);
  const [attempt, setAttempt] = useState(0);
  const requestKey = JSON.stringify([key, attempt]);
  const [result, setResult] = useState<{ key: string; alerts: RiskAlertItem[] | null } | null>(null);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    api.get<RiskAlertItem[]>('/api/risk/alerts', {
      params: { crop, region, season, variety, yield: yieldVal },
      signal: controller.signal,
    }).then(({ data }) => {
      if (!controller.signal.aborted) setResult({ key: requestKey, alerts: sortAlertsBySeverity(data) });
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ key: requestKey, alerts: null });
    });
    return () => controller.abort();
  }, [enabled, requestKey, crop, region, season, variety, yieldVal]);
  const current = enabled && result?.key === requestKey ? result : null;
  return {
    enabled,
    alerts: current?.alerts ?? [],
    loading: enabled && !current,
    error: current?.alerts === null,
    warningCount: current?.alerts?.length,
    retry: () => setAttempt(n => n + 1),
  };
}

export const WarningCards: React.FC<ReturnType<typeof useFieldWarnings>> = ({
  enabled, alerts, loading, error, retry,
}) => {
  const { t } = useLanguage();
  const [toggled, setToggled] = useState<{ alerts: RiskAlertItem[]; id: string | null } | null>(null);
  const expandedId = toggled?.alerts === alerts ? toggled.id : alerts[0]?.id;
  const getCategoryIcon = (category: string) => {
    switch (category) {
      case 'pest':
        return <Bug className="w-4 h-4 text-rose-600" />;
      case 'moisture':
        return <Droplets className="w-4 h-4 text-sky-600" />;
      case 'climate':
        return <CloudRain className="w-4 h-4 text-indigo-600" />;
      case 'yield':
        return <TrendingDown className="w-4 h-4 text-amber-600" />;
      default:
        return <AlertTriangle className="w-4 h-4 text-amber-600" />;
    }
  };

  const getCardStyle = (level: 'high' | 'medium' | 'low') => {
    switch (level) {
      case 'high':
        return {
          borderLeft: 'border-l-4 border-l-red-600',
          bg: 'bg-red-50/60',
          border: 'border-red-200/80',
          titleColor: 'text-red-900',
          badge: 'high' as const,
        };
      case 'medium':
        return {
          borderLeft: 'border-l-4 border-l-amber-500',
          bg: 'bg-amber-50/50',
          border: 'border-amber-200/80',
          titleColor: 'text-amber-950',
          badge: 'medium' as const,
        };
      default:
        return {
          borderLeft: 'border-l-4 border-l-emerald-600',
          bg: 'bg-emerald-50/40',
          border: 'border-emerald-200/80',
          titleColor: 'text-emerald-950',
          badge: 'low' as const,
        };
    }
  };

  if (!enabled) {
    return <p className="text-xs text-slate-600">{t("সতর্কতা দেখতে বর্তমান নির্বাচনের পূর্বাভাস চালান।", "Run a forecast for the current selection to check field warnings.")}</p>;
  }
  if (loading) {
    return (
      <div className="space-y-2.5">
        <div className="h-20 bg-slate-100/80 animate-pulse rounded-xl" />
        <div className="h-16 bg-slate-100/60 animate-pulse rounded-xl" />
      </div>
    );
  }

  if (error) {
    return (
      <ErrorState
        compact={true}
        featureName={t('ঝুঁকি সতর্কতা', 'Risk Alert')}
        onRetry={retry}
      />
    );
  }

  if (alerts.length === 0) {
    return (
      <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-center gap-2">
        <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
        <span>{t('বর্তমান নির্বাচনের জন্য কোনো মাঠ সতর্কতা পাওয়া যায়নি।', 'No field warnings were returned for this selection.')}</span>
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      {alerts.map((alert) => {
        const style = getCardStyle(alert.level);
        const isExpanded = expandedId === alert.id;
        const title = t(alert.title_bn || alert.title, alert.title_en || alert.title);
        const desc = t(alert.description_bn || alert.description, alert.description_en || alert.description);
        const action = t(alert.action_bn || '', alert.action_en || '');

        return (
          <div
            key={alert.id}
            className={`rounded-xl border ${style.border} ${style.bg} ${style.borderLeft} p-3.5 shadow-sm transition-all duration-200`}
          >
            <div
              className="flex items-start justify-between gap-2 cursor-pointer select-none"
              onClick={() => setToggled({ alerts, id: isExpanded ? null : alert.id })}
            >
              <div className="flex items-start gap-2.5 flex-1 min-w-0">
                <div className="mt-0.5 p-1 rounded-lg bg-white/80 shadow-xs border border-black/5 flex-shrink-0">
                  {getCategoryIcon(alert.category)}
                </div>
                <div>
              <div className="flex items-center gap-2 flex-wrap mb-1">
                <h4 className={`text-xs font-bold leading-snug ${style.titleColor}`}>
                  {title}
                </h4>
                <span className="text-[10px] uppercase font-bold tracking-wider px-1.5 py-0.5 rounded bg-white/80 border border-black/5 text-slate-600">
                  {alert.category}
                </span>
                {alert.verified === false && (
                  <span className="text-[10px] uppercase font-bold tracking-wider px-1.5 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-700">
                    {t('যাচাই হয়নি', 'not verified')}
                  </span>
                )}
              </div>
                  <p className="text-[12px] text-slate-700 leading-relaxed">
                    {desc}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-1 flex-shrink-0 pt-0.5 text-slate-400 hover:text-slate-700">
                {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </div>
            </div>

            {/* Action Item Accordion */}
            {isExpanded && action && (
              <div className="mt-2.5 pt-2.5 border-t border-black/5 flex items-start gap-2 bg-white/60 p-2.5 rounded-lg">
                <Info className="w-3.5 h-3.5 text-emerald-700 flex-shrink-0 mt-0.5" />
                <div className="text-[11px] text-emerald-950 font-medium leading-relaxed">
                  <span className="font-bold text-emerald-900 mr-1">
                    {t('প্রস্তাবিত পদক্ষেপ:', 'Recommended Action:')}
                  </span>
                  {action}
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
