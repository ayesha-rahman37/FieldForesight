import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { useMinDelay } from '../../hooks/useMinDelay';
import { Skeleton } from '../../components/common/SkeletonLoader';
import { ErrorState } from '../../components/common/ErrorState';
import { getNDVI } from '../../api/ndvi';
import type { WeatherForecastResponse } from '../../api/weather';
import type { NDVIResponse } from '../vegetation-health/types';

interface VegetationDriverCardProps {
  region: string;
  weather?: WeatherForecastResponse | null;
}

export const VegetationDriverCard: React.FC<VegetationDriverCardProps> = ({
  region,
  weather,
}) => {
  const { t } = useLanguage();

  const [ndviData, setNdviData] = useState<NDVIResponse | null>(null);
  const [rawNdviLoading, setRawNdviLoading] = useState(true);
  const [ndviError, setNdviError] = useState(false);

  const ndviLoading = useMinDelay(rawNdviLoading, 250);

  const fetchNDVI = async () => {
    if (!region) {
      setRawNdviLoading(false);
      return;
    }
    setRawNdviLoading(true);
    setNdviError(false);
    try {
      const res = await getNDVI(region);
      setNdviData(res);
    } catch {
      setNdviError(true);
    } finally {
      setRawNdviLoading(false);
    }
  };

  useEffect(() => {
    void fetchNDVI();
  }, [region]);

  const regionalNdvi = ndviData?.region.toLowerCase() === region.toLowerCase() ? ndviData : null;
  const ndviValue = regionalNdvi?.ndvi_value ?? null;
  const normalizedNdvi = ndviValue === null ? 0 : Math.min(1, Math.max(0.12, ndviValue));
  const radius = 23;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - normalizedNdvi * circumference;

  let ringColor = '#D97706'; // Amber for Moderate
  let badgeClass = 'bg-amber-50 border-amber-200 text-amber-800';
  let statusLabel = t('মাঝারি', 'Moderate');
  let statusDesc = t(
    'আঞ্চলিক সবুজত্ব মাঝারি; নির্দিষ্ট জমির মাপ নয়।',
    'Moderate regional vegetation greenness; not a crop-specific field measurement.'
  );

  if (ndviValue === null) {
    ringColor = '#94A3B8';
    badgeClass = 'bg-slate-50 border-slate-200 text-slate-600';
    statusLabel = t('উপাত্ত নেই', 'Data not available');
    statusDesc = t(
      'এই অঞ্চলের NDVI উপাত্ত এখন পাওয়া যাচ্ছে না।',
      'NDVI data is not available for this region.'
    );
  } else if (ndviData) {
    const sLower = ndviData.vegetation_status.toLowerCase();
    if (sLower.includes('healthy') || sLower.includes('ভাল') || sLower.includes('উত্তম')) {
      ringColor = '#059669';
      badgeClass = 'bg-emerald-50 border-emerald-200 text-emerald-800';
      statusLabel = t('উত্তম', 'Healthy');
      statusDesc = t(
        'আঞ্চলিক সবুজত্ব বেশি; নির্দিষ্ট জমির মাপ নয়।',
        'High regional vegetation greenness; not a crop-specific field measurement.'
      );
    } else if (sLower.includes('poor') || sLower.includes('খারাপ')) {
      ringColor = '#DC2626';
      badgeClass = 'bg-red-50 border-red-200 text-red-700';
      statusLabel = t('দুর্বল', 'Poor');
      statusDesc = t(
        'আঞ্চলিক সবুজত্ব কম; নির্দিষ্ট জমির মাপ নয়।',
        'Low regional vegetation greenness; not a crop-specific field measurement.'
      );
    }
  }

  const regionalWeather = weather?.available && weather.region.toLowerCase() === region.toLowerCase() ? weather : null;
  const firstDay = regionalWeather?.daily[0];
  const rainValue = firstDay?.precipitation_mm;
  const rain = typeof rainValue === 'number' && Number.isFinite(rainValue) ? rainValue.toFixed(1) + ' mm'
    : firstDay?.precipitation_outlook === 'indicated' ? t('বৃষ্টির ইঙ্গিত', 'Rain indicated')
    : firstDay?.precipitation_outlook === 'none_indicated' ? t('বৃষ্টির ইঙ্গিত নেই', 'No rain indicated')
    : t('তথ্য নেই', 'Unavailable');
  const maxTemp = firstDay?.temperature_max;
  const temperature = typeof maxTemp === 'number' && Number.isFinite(maxTemp) ? maxTemp.toFixed(1) + ' °C' : t('তথ্য নেই', 'Unavailable');
  const indicators = [
    { label: t('বৃষ্টিপাত', 'Rainfall forecast'), value: rain, color: 'bg-blue-500' },
    { label: t('আঞ্চলিক এনডিভিআই', 'Regional NDVI'), value: ndviValue === null ? t('তথ্য নেই', 'Unavailable') : ndviValue.toFixed(2), color: 'bg-emerald-500' },
    { label: t('সর্বোচ্চ তাপমাত্রা', 'Forecast daily high'), value: temperature, color: 'bg-amber-500' },
  ];

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs">
      {/* 1. VEGETATION HEALTH */}
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-600">
          {t('ভেজিটেশন হেলথ', 'VEGETATION HEALTH')}
        </h3>
        <span className="text-[10px] font-medium text-slate-400">
          {ndviData?.fresh
            ? t('এনডিভিআই ক্যাশ (সাম্প্রতিক)', 'NDVI cache (recent)')
            : t('এনডিভিআই ক্যাশ (আনুমানিক)', 'NDVI cache (estimate)')}
        </span>
      </div>

      {ndviLoading ? (
        <div className="flex items-center gap-3.5 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Skeleton width="56px" height="56px" borderRadius="9999px" className="shrink-0" />
          <div className="space-y-2 flex-1">
            <Skeleton width="70px" height="16px" borderRadius="6px" />
            <Skeleton width="120px" height="12px" borderRadius="4px" />
          </div>
        </div>
      ) : ndviError ? (
        <ErrorState
          message={t('ভেজিটেশন লোড করা যায়নি', 'Failed to load vegetation data')}
          featureName={t('ভেজিটেশন হেলথ', 'Vegetation Health')}
          onRetry={fetchNDVI}
        />
      ) : (
        <div className="p-3.5 rounded-xl bg-slate-50/90 border border-slate-200/70 flex items-center gap-3.5">
          {/* Circular Gauge */}
          <div className="relative w-14 h-14 shrink-0">
            <svg width="56" height="56" viewBox="0 0 56 56">
              <circle cx="28" cy="28" r={radius} fill="none" stroke="#E2E8F0" strokeWidth="5" />
              <circle
                cx="28"
                cy="28"
                r={radius}
                fill="none"
                stroke={ringColor}
                strokeWidth="5"
                strokeDasharray={circumference}
                strokeDashoffset={strokeDashoffset}
                strokeLinecap="round"
                transform="rotate(-90 28 28)"
                style={{ transition: 'stroke-dashoffset 0.8s ease' }}
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center text-xs font-extrabold text-slate-900">
              {ndviValue === null ? '—' : ndviValue.toFixed(2)}
            </div>
          </div>

          {/* Right Info */}
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${badgeClass}`}>
                {statusLabel}
              </span>
              <span className="text-[10px] font-medium text-slate-400">NDVI Index</span>
              {ndviValue !== null && ndviData && !ndviData.fresh && (
                <span className="px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-700 text-[9px] font-bold">
                  {t('আনুমানিক, লাইভ নয়', 'Estimate, not live')}
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-700 font-medium leading-snug mt-1">
              {statusDesc}
            </p>
          </div>
        </div>
      )}

      {/* 2. DRIVER ATTRIBUTION */}
      <div className="mt-5">
        <h4 className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-3">
          {t('ড্রাইভার অ্যাট্রিবিউশন', 'DRIVER ATTRIBUTION')}
        </h4>

        <p className="text-[10px] leading-snug text-slate-500 mb-2">
          {t('এগুলো পরিবেশের সূচক। মৌসুমি ফলনের মডেলে এই তথ্য ব্যবহার হয়নি, তাই ফলনে এদের অবদান বা শতাংশ নির্ধারণ করা হয়নি।', 'Environmental context only. These inputs are not used by the seasonal model, so their contributions to yield are not quantified.')}
        </p>
        <div className="space-y-1.5">
          {indicators.map((item) => (
            <div key={item.label} className="flex items-center justify-between gap-2 text-[11px] border-b border-slate-100 py-1">
              <span className="flex items-center gap-1.5 text-slate-600"><span className={'w-2 h-2 rounded-full ' + item.color} />{item.label}</span>
              <span className="font-bold text-right text-slate-900">{item.value}</span>
            </div>
          ))}
        </div>
        <p className="text-[10px] text-slate-500 mt-2">
          {firstDay ? <>{t('আবহাওয়ার পূর্বাভাস:', 'Weather forecast:')} {firstDay.date} · {regionalWeather?.source}{regionalWeather?.is_stale ? ' · ' + t('পুরোনো ক্যাশ', 'Stale cache') : ''}</> : t('আবহাওয়ার তথ্য পাওয়া যায়নি।', 'Weather data unavailable.')}
          {' · '}{t('মাটির তথ্য পাওয়া যায়নি; NDVI মাটির মাপ নয়।', 'Soil data unavailable; NDVI is not a soil measurement.')}
        </p>
      </div>
    </div>
  );
};
