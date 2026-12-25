import React, {useState} from 'react';
import {useLanguage} from '../../context/LanguageContext';
import {SlidersHorizontal} from 'lucide-react';
import type {WeatherForecastResponse} from '../../api/weather';
import {scenarioPlanning} from './scenarioPlanning';

type Props={crop:string;region:string;season:string;baselineYield:number;weather:WeatherForecastResponse|null};
export const SimulationScenariosCard:React.FC<Props>=({crop,region,season,baselineYield,weather})=>{
 const {t}=useLanguage();
 const [rain,setRain]=useState(0), [temp,setTemp]=useState(0), [yieldChange,setYieldChange]=useState(0);
 const result=scenarioPlanning(baselineYield,rain,temp,yieldChange,weather);
 const signed=(n:number)=>n>0?'+'+n:String(n);
 const usableWeather=weather && weather.available;
 return <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs">
  <div className="flex items-center gap-2 mb-3"><SlidersHorizontal className="w-4 h-4 text-emerald-700"/><h3 className="text-[11px] font-bold uppercase tracking-wider text-slate-800">{t('সিমুলেশন সিনারিও','SIMULATION SCENARIOS')}</h3></div>
  <p className="text-xs text-slate-600">{crop} · {region} · {season}</p>
  <p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs leading-relaxed text-amber-900">{t('এটি কী-হলে-কী পরিকল্পনা, যাচাই করা জলবায়ু-ফলন মডেল নয়। আবহাওয়ার পরিবর্তন নিজে থেকে ফলন পরিবর্তন করে না।','This is a what-if planning exercise, not a validated climate-to-yield model. Changing weather assumptions does not automatically change the yield forecast.')}</p>
  <div className="space-y-4 mt-4">
   <label className="block text-xs font-semibold text-slate-700">{t('বৃষ্টিপাতের পরিবর্তন','Rainfall variance')} <strong className="float-right">{signed(rain)}%</strong>
    <input type="range" aria-label={t('বৃষ্টিপাতের পরিবর্তন','Rainfall variance')} min="-50" max="50" step="5" value={rain} onChange={e=>setRain(Number(e.target.value))} className="block w-full mt-2 accent-emerald-700"/>
   </label>
   <p className="text-xs text-slate-600">{t('ধরা বৃষ্টিপাত','Assumed rainfall')}: <strong>{result.rainfallPercentOfBaseline}%</strong> {t('মূল অবস্থার তুলনায়','of baseline')}.
   {result.rainfallMm!==null && result.rainfallDate ? <span> {result.rainfallDate}: {result.baselineRainfallMm?.toFixed(1)} → {result.rainfallMm.toFixed(1)} mm ({t('কল্পিত','hypothetical')})</span>:<span> {t('পরিমাণগত বৃষ্টির তথ্য নেই; মিমি বলা যাবে না।','No available numeric rainfall baseline; millimetres cannot be calculated.')}</span>}</p>
   <label className="block text-xs font-semibold text-slate-700">{t('তাপমাত্রার পরিবর্তন','Temperature shift')} <strong className="float-right">{signed(temp)}°C</strong>
    <input type="range" aria-label={t('তাপমাত্রার পরিবর্তন','Temperature shift')} min="-5" max="5" step="0.5" value={temp} onChange={e=>setTemp(Number(e.target.value))} className="block w-full mt-2 accent-emerald-700"/>
   </label>
   <p className="text-xs text-slate-600">{result.temperatureDate && result.temperatureC!==null ? <>{result.temperatureDate}: {t('দৈনিক সর্বোচ্চ তাপমাত্রা','Daily high')} {result.baselineTemperatureC?.toFixed(1)}°C → <strong>{result.temperatureC.toFixed(1)}°C</strong> ({t('কল্পিত','hypothetical')})</>:<>{t('মূল তাপমাত্রার তুলনায়','Relative to baseline')}: {signed(temp)}°C. {t('সংখ্যাগত আবহাওয়া পাওয়া যায়নি।','No numeric weather baseline available.')}</>}</p>
   {usableWeather&&<p className="text-[11px] text-slate-500">{t('আবহাওয়ার উৎস','Weather source')}: {weather.source}{weather.is_stale?' · '+t('পুরোনো','stale'):''}. {t('এটি পরিবর্তিত আবহাওয়ার পূর্বাভাস নয়।','This is not a new weather forecast.')}</p>}
   <div className="border-t border-slate-200 pt-3 space-y-2">
    <h4 className="text-xs font-bold text-slate-800">{t('আলাদা ফলন অনুমান','Separate yield assumption')}</h4>
    <p className="text-xs text-slate-600">{t('পরিকল্পনার জন্য নিজে ফলন কমা বা বাড়ার শতাংশ ধরুন। এর সঙ্গে উপরের আবহাওয়ার সরাসরি সম্পর্ক ধরা হয়নি।','Choose your own yield change for planning. It is independent of the weather sliders above.')}</p>
    <label className="block text-xs font-semibold text-slate-700">{t('নিজের ফলন পরিবর্তনের অনুমান','Your assumed yield change')} <strong className="float-right">{signed(yieldChange)}%</strong>
      <input type="range" aria-label={t('নিজের ফলন পরিবর্তনের অনুমান','Assumed yield change')} min="-50" max="50" step="5" value={yieldChange} onChange={e=>setYieldChange(Number(e.target.value))} className="block w-full mt-2 accent-emerald-700"/></label>
    <p role="status" className="rounded-lg bg-emerald-50 p-2 text-sm text-emerald-900">{t('মূল পূর্বাভাস','Base forecast')} {baselineYield.toFixed(2)} → <strong>{result.planningYield.toFixed(2)} t/ha</strong> ({t('শুধু পরিকল্পনা','planning only')})</p>
    <button type="button" className="text-xs underline text-emerald-800" onClick={()=>{setRain(0);setTemp(0);setYieldChange(0)}}>{t('রিসেট','Reset assumptions')}</button>
   </div>
  </div>
 </section>;
};
