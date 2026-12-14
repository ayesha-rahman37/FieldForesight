import React, { useState, useEffect, useRef } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { SlidersHorizontal } from 'lucide-react';
import { runScenario } from '../../api/scenario';
import type { ScenarioResponse } from '../scenario-planner/types';

interface SimulationScenariosCardProps {
  crop: string;
  region: string;
  season: string;
  variety?: string;
  cropping_type?: string;
  baselineReady: boolean;
  onScenarioChange?: (
    result: ScenarioResponse | null,
    rainfallAdj: number,
    tempAdj: number
  ) => void;
}

export const SimulationScenariosCard: React.FC<SimulationScenariosCardProps> = ({
  crop,
  region,
  season,
  variety = 'HYV',
  cropping_type = 'single',
  baselineReady,
  onScenarioChange,
}) => {
  const { t } = useLanguage();
  const [rainfallAdj, setRainfallAdj] = useState<number>(0);
  const [tempAdj, setTempAdj] = useState<number>(0);

  const [status, setStatus] = useState<'idle' | 'loading' | 'error' | 'ready'>('idle');
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<ScenarioResponse | null>(null);
  const onChange = useRef(onScenarioChange);
  useEffect(() => { onChange.current = onScenarioChange; }, [onScenarioChange]);

  const isSliderActive = rainfallAdj !== 0 || tempAdj !== 0;

  useEffect(() => {
    setResult(null);
    onChange.current?.(null, 0, 0);
    if (!baselineReady || !isSliderActive) {
      setStatus('idle');
      return;
    }
    setStatus('loading');
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await runScenario({
          crop, region, season, variety, cropping_type,
          rainfall_adjustment_percent: rainfallAdj,
          temperature_adjustment_percent: tempAdj * 10,
        }, controller.signal);
        if (controller.signal.aborted) return;
        if (![response.original_yield, response.adjusted_yield, response.lower_bound,
          response.upper_bound].every(Number.isFinite) || response.original_yield <= 0) {
          throw new Error('No usable scenario result');
        }
        setResult(response);
        setStatus('ready');
        onChange.current?.(response, rainfallAdj, tempAdj);
      } catch {
        if (!controller.signal.aborted) setStatus('error');
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [baselineReady, isSliderActive, rainfallAdj, tempAdj, crop, region, season, variety, cropping_type, attempt]);

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-emerald-700" />
          <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('সিমুলেশন সিনারিও', 'SIMULATION SCENARIOS')}
          </h3>
        </div>
        <span className="px-2 py-0.5 rounded-md bg-slate-50 border border-slate-200 text-[10px] font-semibold text-slate-500">
          {t("আনুমানিক", "Estimated")}
        </span>
      </div>

      <div className="space-y-4">
        {/* Slider 1: Rainfall Variance */}
        <div>
          <div className="flex items-center justify-between text-xs font-semibold text-slate-700 mb-1.5">
            <span>{t('বৃষ্টিপাতের পরিবর্তন', 'Rainfall Variance')}</span>
            <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
              {rainfallAdj > 0 ? `+${rainfallAdj}%` : `${rainfallAdj}%`}
            </span>
          </div>

          <div className="relative py-1">
            <input
              type="range"
              aria-label={t("বৃষ্টিপাতের পরিবর্তন", "Rainfall variance")}
              disabled={!baselineReady}
              min="-50"
              max="50"
              value={rainfallAdj}
              onChange={(e) => setRainfallAdj(Number(e.target.value))}
              className="w-full accent-[#047857] h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer"
            />
            <div className="flex justify-between text-[10px] font-medium text-slate-400 mt-1">
              <span>-50%</span>
              <span>Baseline</span>
              <span>+50%</span>
            </div>
          </div>
        </div>

        {/* Slider 2: Temperature Shift */}
        <div>
          <div className="flex items-center justify-between text-xs font-semibold text-slate-700 mb-1.5">
            <span>{t('তাপমাত্রার পরিবর্তন', 'Temperature Shift')}</span>
            <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
              {tempAdj > 0 ? `+${tempAdj}°C` : `${tempAdj}°C`}
            </span>
          </div>

          <div className="relative py-1">
            <input
              type="range"
              aria-label={t("তাপমাত্রার পরিবর্তন", "Temperature shift")}
              disabled={!baselineReady}
              min="-5"
              max="5"
              step="0.5"
              value={tempAdj}
              onChange={(e) => setTempAdj(Number(e.target.value))}
              className="w-full accent-[#047857] h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer"
            />
            <div className="flex justify-between text-[10px] font-medium text-slate-400 mt-1">
              <span>-5°C</span>
              <span>Baseline</span>
              <span>+5°C</span>
            </div>
          </div>
        </div>
        <div role="status" className="text-xs text-slate-700">
          {!baselineReady
            ? t('এই ফসল, জেলা ও মৌসুমের পূর্বাভাস আগে চালান।', 'Run a forecast for the current selection first.')
            : status === 'loading'
            ? t('ফলন আবার হিসাব হচ্ছে…', 'Recalculating yield…')
            : status === 'error'
            ? <>{t('সিমুলেশন পাওয়া যাচ্ছে না। মূল ফলন অপরিবর্তিত দেখানো হচ্ছে।', 'Simulation unavailable. The baseline forecast is still shown.')}
                {' '}<button type="button" className="underline" onClick={() => setAttempt(n => n + 1)}>{t('আবার চেষ্টা করুন', 'Try again')}</button></>
            : result
            ? t(
                `মূল ফলন ${result.original_yield.toFixed(2)} → সিমুলেশন ${result.adjusted_yield.toFixed(2)} টন/হেক্টর। এটি আনুমানিক হিসাব।`,
                `Baseline ${result.original_yield.toFixed(2)} → simulated ${result.adjusted_yield.toFixed(2)} t/ha. This is an estimate.`
              )
            : t('আনুমানিক প্রভাব দেখতে স্লাইডার সরান।', 'Move a slider to see the estimated impact.')}
        </div>
      </div>
    </div>
  );
};
