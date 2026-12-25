import React, { useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { SlidersHorizontal } from 'lucide-react';
import type { WeatherForecastResponse } from '../../api/weather';
import { scenarioPlanning } from './scenarioPlanning';

type Props = { crop: string; region: string; season: string; baselineYield: number; weather: WeatherForecastResponse | null };

export const SimulationScenariosCard: React.FC<Props> = ({ crop, region, season, baselineYield, weather }) => {
  const { t } = useLanguage();
  const [rain, setRain] = useState(0), [temp, setTemp] = useState(0), [yieldChange, setYieldChange] = useState(0);
  const result = scenarioPlanning(baselineYield, rain, temp, yieldChange, weather);
  const signed = (n: number) => n > 0 ? '+' + n : String(n);
  const valueClass = 'px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold';
  return (
    <section className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs" aria-label={t('সিমুলেশন সিনারিও', 'Simulation scenarios')}>
      <div className="flex items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-emerald-700" />
          <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-800">{t('সিমুলেশন সিনারিও', 'SIMULATION SCENARIOS')}</h3>
        </div>
        <button type="button" className="text-[11px] font-semibold text-emerald-800 underline" onClick={() => { setRain(0); setTemp(0); setYieldChange(0); }}>{t('রিসেট', 'Reset assumptions')}</button>
      </div>
      <p className="mb-3 text-[11px] leading-snug text-slate-500">{t('আবহাওয়ার কাল্পনিক পরিবর্তন; ফলনের নতুন পূর্বাভাস নয়।', 'Weather what-if only; not a new yield forecast.')}</p>
      <div className="space-y-3">
        <div>
          <label className="flex justify-between items-center gap-2 text-xs font-semibold text-slate-700" htmlFor="scenario-rain">{t('বৃষ্টিপাতের পরিবর্তন', 'Rainfall variance')}<strong className={valueClass}>{signed(rain)}%</strong></label>
          <input id="scenario-rain" type="range" aria-label={t('বৃষ্টিপাতের পরিবর্তন','Rainfall variance')} min="-50" max="50" step="5" value={rain} onChange={e => setRain(Number(e.target.value))} className="w-full accent-[#047857] h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer my-2" />
          <div className="flex justify-between text-[10px] text-slate-400"><span>-50%</span><span>Baseline</span><span>+50%</span></div>
          <p className="mt-1 text-[11px] text-slate-600" role="status">{t('ধরা বৃষ্টি', 'Assumed rainfall')}: <strong>{result.rainfallPercentOfBaseline}%</strong> {t('মূলের', 'of baseline')}{result.rainfallMm !== null && result.rainfallDate ? <span> · {result.rainfallDate}: {result.baselineRainfallMm?.toFixed(1)} → {result.rainfallMm.toFixed(1)} mm</span> : <span> · {t('মিমি তথ্য নেই', 'No mm baseline')}</span>}</p>
        </div>
        <div>
          <label className="flex justify-between items-center gap-2 text-xs font-semibold text-slate-700" htmlFor="scenario-temp">{t('তাপমাত্রার পরিবর্তন', 'Temperature shift')}<strong className={valueClass}>{signed(temp)}°C</strong></label>
          <input id="scenario-temp" type="range" aria-label={t('তাপমাত্রার পরিবর্তন','Temperature shift')} min="-5" max="5" step="0.5" value={temp} onChange={e => setTemp(Number(e.target.value))} className="w-full accent-[#047857] h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer my-2" />
          <div className="flex justify-between text-[10px] text-slate-400"><span>-5°C</span><span>Baseline</span><span>+5°C</span></div>
          <p className="mt-1 text-[11px] text-slate-600" role="status">{result.temperatureDate && result.temperatureC !== null ? <>{result.temperatureDate}: {t('সর্বোচ্চ','Daily high')} {result.baselineTemperatureC?.toFixed(1)}°C → <strong>{result.temperatureC.toFixed(1)}°C</strong></> : <>{t('মূলের তুলনায়', 'Relative to baseline')}: {signed(temp)}°C · {t('তাপমাত্রার তথ্য নেই', 'No numeric baseline')}</>}</p>
        </div>
      </div>
      <details className="mt-3 border-t border-slate-100 pt-2 text-xs text-slate-600">
        <summary className="cursor-pointer font-semibold text-emerald-800">{t('ফলনের ঐচ্ছিক অনুমান', 'Optional yield assumption')} · {result.planningYield.toFixed(2)} t/ha</summary>
        <div className="mt-3 space-y-2">
          <p>{t('নিজে ফলনের পরিবর্তন ধরুন; এটি আবহাওয়ার স্লাইডার থেকে আলাদা।','Set your own yield change, independent of the weather sliders.')}</p>
          <label className="flex justify-between font-semibold text-slate-700" htmlFor="scenario-yield">{t('ফলনের ধরা পরিবর্তন','Assumed yield change')} <strong>{signed(yieldChange)}%</strong></label>
          <input id="scenario-yield" type="range" aria-label={t('ফলনের ধরা পরিবর্তন','Assumed yield change')} min="-50" max="50" step="5" value={yieldChange} onChange={e=>setYieldChange(Number(e.target.value))} className="block w-full accent-emerald-700"/>
          <p role="status" className="rounded-lg bg-emerald-50 p-2 text-emerald-900">{t('মূল পূর্বাভাস','Base forecast')} {baselineYield.toFixed(2)} → <strong>{result.planningYield.toFixed(2)} t/ha</strong> ({t('শুধু পরিকল্পনা','planning only')})</p>
          <p className="text-[11px] text-slate-500">{crop} · {region} · {season}{weather?.available ? ' · ' + weather.source + (weather.is_stale ? ' · ' + t('পুরোনো','stale') : '') : ''}</p>
        </div>
      </details>
    </section>
  );
};
