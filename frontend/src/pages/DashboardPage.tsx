import { apiDocsUrl } from '../api/docs';
import React, { useCallback, useEffect, useState, useRef } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Phone, Sprout, BarChart3, Satellite, ShieldAlert, Sparkles, RotateCcw } from 'lucide-react';
import { Loader } from '../components/common/Loader';
import { ErrorState } from '../components/common/ErrorState';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { useLanguage } from '../context/LanguageContext';
import type { DashboardSection } from '../components/layout/DashboardNav';
import { fetchSeasonalReport, findSeasonalForecast, planningPath, readPlanningSelection, selectionFromSearch, storePlanningSelection, type SeasonalForecast, type SeasonalReport } from '../api/seasonalYield';
import type { WeatherForecastResponse } from '../api/weather';
import type { CropPlanResponse } from '../api/dataOwnership';
import { fetchCrops, fetchRegions } from '../api/auth';
import { MyDataPanel } from '../features/personalization/MyDataPanel';
import { UserProfile } from '../features/personalization/UserProfile';
import { AdminPanel } from '../features/admin/AdminPanel';
import { ProtectedRoute } from '../components/common/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { useChat } from '../context/ChatContext';

// Dashboard Cards
import { ParametersCard } from '../features/forecast/ParametersCard';
import { VegetationDriverCard } from '../features/forecast/VegetationDriverCard';
import { SimulationScenariosCard } from '../features/forecast/SimulationScenariosCard';
import { RegionalContextCard } from '../features/forecast/RegionalContextCard';
import { AdvisoryRisksCard } from '../features/forecast/AdvisoryRisksCard';
import { WeatherForecastCard } from '../features/forecast/WeatherForecastCard';
import { SeasonalYieldCard } from '../features/forecast/SeasonalYieldCard';
import { TodaysActionsCard } from '../features/forecast/TodaysActionsCard';
import { WarningCards, useFieldWarnings } from '../features/advisory/WarningCards';
import { LiveAgriNewsTicker } from '../features/forecast/LiveAgriNewsTicker';

interface DashboardPageProps {
  initialCrop?: string;
  initialRegion?: string;
}

const SEASONS_BY_CROP: Record<string, string[]> = {
  Rice: ['Aus', 'Aman', 'Boro'],
  Maize: ['Rabi', 'Kharif'],
  Wheat: ['Rabi'],
  Potato: ['Rabi'],
  Mustard: ['Rabi'],
  Lentil: ['Rabi'],
  Jute: ['Kharif'],
};

const defaultSeasonFor = (crop: string): string => SEASONS_BY_CROP[crop]?.[0] ?? '';

const forecastKey = (crop: string, region: string, season: string) => JSON.stringify([crop,region,season]);

export const DashboardPage: React.FC<DashboardPageProps> = ({
  initialCrop = '',
  initialRegion = '',
}) => {
  const { user, loading: authLoading } = useAuth();
  const { t } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();
  const { setPageContext } = useChat();

  const getTabFromURL = (): DashboardSection => {
    const params = new URLSearchParams(location.search);
    const tab = params.get('tab');
    if (tab === 'my-data' || tab === 'profile' || tab === 'admin') return tab as DashboardSection;
    return 'overview';
  };

  const querySelection = selectionFromSearch(location.search);
  const storedSelection = readPlanningSelection(user?.id);
  const initialSelection = { ...storedSelection, ...Object.fromEntries(Object.entries(querySelection).filter(([,v]) => v)) };

  const [activeSection, setActiveSection] = useState<DashboardSection>(getTabFromURL());
  const [crops, setCrops] = useState<string[]>([]);
  const [regions, setRegions] = useState<string[]>([]);

  const [selectedCrop, setSelectedCrop] = useState(initialCrop || initialSelection.crop || '');
  const [selectedRegion, setSelectedRegion] = useState(initialRegion || initialSelection.region || '');
  const [selectedSeason, setSelectedSeason] = useState(initialSelection.season || defaultSeasonFor(initialCrop || initialSelection.crop || ''));
  const [selectedVariety, setSelectedVariety] = useState('HYV');
  const [selectedCroppingType, setSelectedCroppingType] = useState('single');
  const [baselineKey,setBaselineKey] = useState('');
  const [prediction,setPrediction] = useState<SeasonalForecast | null>(null);
  const [report,setReport] = useState<SeasonalReport | null>(null);
  const [weather,setWeather] = useState<WeatherForecastResponse | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const [loading,setLoading] = useState(false);
  const [error,setError] = useState(false);
  const [forecastStarted,setForecastStarted] = useState(false);
  const [savedPlan,setSavedPlan] = useState<CropPlanResponse | null>(null);

  useEffect(() => {
    setActiveSection(getTabFromURL());
  }, [location.search]);

  const currentForecastKey = forecastKey(selectedCrop,selectedRegion,selectedSeason);
  const baselineReady = !!prediction && !!report && !loading && !error && baselineKey===currentForecastKey;
  const displayedYield = baselineReady ? prediction.yield_t_ha : 0;
  const fieldWarnings = useFieldWarnings({
    crop: selectedCrop, region: selectedRegion, season: selectedSeason,
    variety: selectedVariety, yieldVal: displayedYield,
  }, !!user && baselineReady && activeSection === 'overview');

  useEffect(() => {
    setPageContext({
      crop: selectedCrop || undefined, region: selectedRegion || undefined,
      predicted_yield: baselineReady ? displayedYield : null,
    });
  },[selectedCrop,selectedRegion,baselineReady,displayedYield,setPageContext]);

  useEffect(() => {
    if (activeSection !== 'overview' || !selectedCrop || !selectedRegion || !selectedSeason) return;
    const selection = {crop:selectedCrop,region:selectedRegion,season:selectedSeason};
    storePlanningSelection(user?.id,selection);
    const params = new URLSearchParams(location.search);
    params.set('crop',selection.crop); params.set('region',selection.region); params.set('season',selection.season);
    const search = '?' + params.toString();
    if (search !== location.search) navigate({pathname:location.pathname,search},{replace:true});
  }, [selectedCrop,selectedRegion,selectedSeason,activeSection,location.pathname,location.search,navigate,user?.id]);

  const runForecast = useCallback(async () => {
    if (!selectedCrop || !selectedRegion || !selectedSeason) return;
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current=controller;
    setForecastStarted(true); setLoading(true); setError(false);
    setPrediction(null); setReport(null); setWeather(null); setBaselineKey('');
    try {
      const data = await fetchSeasonalReport(controller.signal);
      if (controller.signal.aborted) return;
      const result = findSeasonalForecast(data,{crop:selectedCrop,region:selectedRegion,season:selectedSeason});
      if (!result) { setError(true); return; }
      setBaselineKey(forecastKey(selectedCrop,selectedRegion,selectedSeason));
      setReport(data); setPrediction(result);
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  },[selectedCrop,selectedRegion,selectedSeason]);

  useEffect(() => {
    requestRef.current?.abort(); setLoading(false); setError(false);
    setPrediction(null); setReport(null); setWeather(null); setBaselineKey(''); setForecastStarted(false);
    return () => requestRef.current?.abort();
  },[currentForecastKey]);

  useEffect(() => {
    let alive=true;
    Promise.all([fetchCrops(),fetchRegions()]).then(([cList,rList]) => {
      if (!alive) return;
      setCrops(cList); setRegions(rList);
    }).catch(console.warn);
    return () => {alive=false};
  },[]);
  useEffect(() => {
    if (initialCrop) setSelectedCrop(initialCrop);
    if (initialRegion) setSelectedRegion(initialRegion);
  },[initialCrop,initialRegion]);

  const handlePresetSelect = (presetCrop: string, presetRegion: string, presetSeason?: string) => {
    setSelectedCrop(presetCrop);
    setSelectedRegion(presetRegion);
    setSelectedSeason(presetSeason || defaultSeasonFor(presetCrop));
  };

  const handleCropChange = (crop: string) => {
    setSelectedCrop(crop);
    const options = SEASONS_BY_CROP[crop] || [];
    if (!options.includes(selectedSeason)) {
      setSelectedSeason(options[0] || '');
    }
  };

  const handleClearForecast = () => {
    requestRef.current?.abort();
    setPrediction(null); setReport(null); setWeather(null); setBaselineKey('');
    setLoading(false); setError(false); setForecastStarted(false);
  };

  const renderParameters = () => (
    <ErrorBoundary featureName={t('পূর্বাভাস প্যারামিটার', 'Forecast Parameters')}>
      <ParametersCard
        crops={crops}
        regions={regions}
        selectedCrop={selectedCrop}
        selectedRegion={selectedRegion}
        selectedSeason={selectedSeason}
        selectedCroppingType={selectedCroppingType}
        selectedVariety={selectedVariety}
        onCropChange={handleCropChange}
        onRegionChange={(r) => setSelectedRegion(r)}
        onSeasonChange={(s) => setSelectedSeason(s)}
        onCroppingTypeChange={(c) => setSelectedCroppingType(c)}
        onVarietyChange={(v) => setSelectedVariety(v)}
        onRunForecast={() => void runForecast()}
        onPlanSaved={setSavedPlan}
        loading={loading}
      />
    </ErrorBoundary>
  );

  const renderTodaysActions = () => !!selectedCrop && !!selectedRegion && (
    <ErrorBoundary featureName={t('আজকের করণীয়', "Today's Actions")}>
      <TodaysActionsCard savedPlan={savedPlan} crop={selectedCrop} region={selectedRegion}
        variety={selectedVariety} season={selectedSeason} />
    </ErrorBoundary>
  );

  const renderOverviewResults = () => {
    if (loading && !prediction) {
      return (
        <section className="bg-white rounded-2xl p-12 shadow-xs border border-slate-200">
          <Loader
            message={t(
              `${selectedRegion || 'নির্বাচিত'} অঞ্চলে ${selectedCrop || 'ফসলের'} পূর্বাভাস তৈরি করা হচ্ছে...`,
              `Generating forecast for ${selectedCrop || 'crop'} in ${selectedRegion || 'region'}...`
            )}
          />
        </section>
      );
    }

    if ((error || !baselineReady) && forecastStarted && !loading) {
      return (
        <section className="bg-white rounded-2xl p-8 shadow-xs border border-slate-200">
          <ErrorState
            message={t(
              'পূর্বাভাস গণনা করতে সমস্যা হয়েছে। অনুগ্রহ করে পুনরায় চেষ্টা করুন।',
              'No validated seasonal estimate is available for these selections. Try again or choose another crop, district and season.'
            )}
            onRetry={() => void runForecast()}
          />
          <div className="mt-5 space-y-4">
            <p className="text-sm text-slate-600">
              {t('লাইভ ব্যক্তিগত পূর্বাভাস এখন পাওয়া যাচ্ছে না। নিচের মৌসুমি অনুমানে আজকের আবহাওয়া বা তোমার জমির তথ্য ধরা হয়নি।',
                'Seasonal yield depends on available historical crop, district and season data. Current weather and farm inputs are advisory context, not forecast inputs.')}
            </p>
            <Link className="font-semibold text-emerald-700 underline" to={
              '/yield-insights?' + new URLSearchParams({ crop: selectedCrop, region: selectedRegion, season: selectedSeason }).toString()
            }>{t('মৌসুমি ফলন দেখুন', 'View Seasonal Yield')}</Link>
          </div>
            {selectedRegion && <SeasonalYieldCard crop={selectedCrop} district={selectedRegion} lockedSeason={selectedSeason || undefined} />}
            {renderParameters()}
            {renderTodaysActions()}
          {selectedRegion && (
            <div className="mt-6">
              <ErrorBoundary featureName={t('আগামী ৭ দিনের আবহাওয়া', 'Next 7 Days Weather')}>
                <WeatherForecastCard region={selectedRegion} days={7} />
              </ErrorBoundary>
            </div>
          )}
        </section>
      );
    }

    if (!baselineReady) {
      return (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* LEFT COLUMN (lg:col-span-4): Parameters Card */}
          <div className="lg:col-span-4 space-y-4">
            {renderParameters()}
            {renderTodaysActions()}
          </div>

          {/* RIGHT COLUMN (lg:col-span-8): Ready for Forecast Guide & Presets */}
          <div className="lg:col-span-8 space-y-5">
            <div className="bg-white border border-slate-200/90 rounded-2xl p-6 sm:p-8 shadow-xs relative overflow-hidden">
              <div className="absolute top-0 right-0 w-72 h-72 bg-gradient-to-bl from-emerald-100/40 via-emerald-50/20 to-transparent rounded-full blur-2xl pointer-events-none" />

              <div className="relative z-10">
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold tracking-wide uppercase mb-3">
                  <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                  <span>{t('কৃত্রিম বুদ্ধিমত্তা ফলন প্ল্যাটফর্ম প্রস্তুত', 'AI Yield Engine Ready')}</span>
                </div>

                <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight">
                  {t('কৃষি ফলন পূর্বাভাস ও ঝুঁকি মূল্যায়ন', 'Agricultural Yield Forecast & Risk Advisory')}
                </h2>

                <p className="mt-2 text-sm text-slate-600 leading-relaxed max-w-2xl">
                  {t(
                    'বাম পাশের প্যানেল থেকে আপনার কাঙ্ক্ষিত কৃষি ফসল ও অঞ্চল (জেলা) নির্বাচন করুন। এরপর "RUN FORECAST & ADVISORY" বাটনে ক্লিক করলে ফলন পূর্বাভাস, আবহাওয়ার তথ্য এবং ঝুঁকি সতর্কতা দেখতে পাবেন।',
                    'Select your target agricultural crop and district from the left panel. Then click "RUN FORECAST & ADVISORY" to see the yield forecast, weather information, and risk alerts.'
                  )}
                </p>

                {/* 3 Core Capabilities */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 mt-6">
                  <div className="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
                    <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center mb-3">
                      <Satellite className="w-4 h-4 text-emerald-700" />
                    </div>
                    <h4 className="text-xs font-bold text-slate-900">
                      {t('ভেজিটেশন ইনডেক্স', 'Vegetation Index')}
                    </h4>
                    <p className="text-[11px] text-slate-500 mt-1 leading-normal">
                      {t('উপগ্রহ চিত্র ও এনডিভিআই সূচক দ্বারা ফসলের পাতার ঘনত্ব ও স্বাস্থ্য বিশ্লেষণ।', 'Normalized Difference Vegetation Index (NDVI) monitoring.')}
                    </p>
                  </div>

                  <div className="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
                    <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center mb-3">
                      <BarChart3 className="w-4 h-4 text-emerald-700" />
                    </div>
                    <h4 className="text-xs font-bold text-slate-900">
                      {t('ফলন প্রক্ষেপণ', 'Yield Forecast')}
                    </h4>
                    <p className="text-[11px] text-slate-500 mt-1 leading-normal">
                      {t('ঐতিহাসিক তথ্যভিত্তিক ফলনের অনুমান।', 'Yield estimates based on available historical data.')}
                    </p>
                  </div>

                  <div className="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
                    <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center mb-3">
                      <ShieldAlert className="w-4 h-4 text-emerald-700" />
                    </div>
                    <h4 className="text-xs font-bold text-slate-900">
                      {t('ঝুঁকি মূল্যায়ন ও পরামর্শ', 'Agronomic Advisory')}
                    </h4>
                    <p className="text-[11px] text-slate-500 mt-1 leading-normal">
                      {t('সার, সেচ ও বালাই দমনে স্থানীয় আবহাওয়া অনুকূল বাংলা পরামর্শ।', 'Localized actionable guidance for optimal harvest output.')}
                    </p>
                  </div>
                </div>

                {/* Quick Presets */}
                <div className="mt-6 pt-5 border-t border-slate-200/70">
                  <div className="text-xs font-bold text-slate-700 mb-2.5">
                    {t('দ্রুত নির্বাচন ও নমুনা পূর্বাভাস (Quick Presets):', 'Quick Presets (Click to Select):')}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {[
                      { crop: 'Rice', region: 'Rangpur', season: 'Boro', label: t('ধান — রংপুর', 'Rice — Rangpur') },
                      { crop: 'Wheat', region: 'Dhaka', season: 'Rabi', label: t('গম — ঢাকা', 'Wheat — Dhaka') },
                      { crop: 'Maize', region: 'Rajshahi', season: 'Rabi', label: t('ভুট্টা — রাজশাহী', 'Maize — Rajshahi') },
                      { crop: 'Potato', region: 'Bogura', season: 'Rabi', label: t('আলু — বগুড়া', 'Potato — Bogura') },
                      { crop: 'Mustard', region: 'Tangail', season: 'Rabi', label: t('সরিষা — টাঙ্গাইল', 'Mustard — Tangail') },
                    ].map((preset) => (
                      <button
                        key={`${preset.crop}-${preset.region}`}
                        type="button"
                        onClick={() => handlePresetSelect(preset.crop, preset.region, preset.season)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                          selectedCrop === preset.crop && selectedRegion === preset.region
                            ? 'bg-emerald-700 text-white border-emerald-700 shadow-xs'
                            : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200 shadow-2xs'
                        }`}
                      >
                        <Sprout className="w-3.5 h-3.5" />
                        <span>{preset.label}</span>
                        {selectedCrop === preset.crop && selectedRegion === preset.region && (
                          <span className="text-[10px] ml-1 bg-emerald-800 px-1.5 py-0.2 rounded text-emerald-100">
                            {t('নির্বাচিত', 'Selected')}
                          </span>
                        )}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      );
    }

    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Active Forecast Summary & Reset Action Bar */}
        <div className="order-8 lg:order-none lg:col-span-12 bg-white/95 backdrop-blur-xs border border-emerald-900/10 rounded-xl px-4 py-2.5 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-2.5 flex-wrap">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-xs font-bold text-slate-800">
              {t('সক্রিয় পূর্বাভাস:', 'Active Forecast:')}{' '}
              <span className="text-emerald-850 font-extrabold">{selectedCrop}</span> ({selectedSeason}) —{' '}
              <span className="text-emerald-850 font-extrabold">{selectedRegion}</span>
            </span>
            <span className="text-[10px] bg-emerald-100 text-emerald-900 font-bold px-2 py-0.5 rounded-full border border-emerald-200">
              {displayedYield.toFixed(2)} t/ha
            </span>
          </div>

          <button
            type="button"
            onClick={handleClearForecast}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold text-slate-600 hover:text-slate-900 bg-slate-100 hover:bg-slate-200/80 border border-slate-200 transition cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5 text-slate-500" />
            <span>{t('নতুন পূর্বাভাস', 'New Forecast')}</span>
          </button>
        </div>

        {/* LEFT COLUMN (lg:col-span-4): Parameters + Simulation Scenarios + Regional Validation Note */}
        <div className="contents lg:col-span-4 lg:flex lg:flex-col lg:gap-4">
          <div className="order-9 lg:order-none">
          {renderParameters()}
          </div>

          <div className="order-10 lg:order-none">
          <ErrorBoundary featureName={t('জলবায়ু সিমুলেশন', 'Climate Simulation')}>
            <SimulationScenariosCard
              crop={selectedCrop}
              region={selectedRegion}
              season={selectedSeason}
              baselineYield={displayedYield}
              weather={weather?.region.toLowerCase() === selectedRegion.toLowerCase() ? weather : null}
              key={currentForecastKey}
            />
          </ErrorBoundary>
          </div>

          <div className="order-11 lg:order-none">
          <ErrorBoundary featureName={t('আঞ্চলিক প্রেক্ষাপট', 'Regional Validation')}>
            <RegionalContextCard region={selectedRegion} crop={selectedCrop} />
          </ErrorBoundary>
          </div>
        </div>

        {/* CENTER COLUMN (lg:col-span-5): Projected Yield + Today's Actions + Risk Evaluation & Advisory */}
        <div className="contents lg:col-span-5 lg:flex lg:flex-col lg:gap-4">
          <div className="order-3 lg:order-none">
          <ErrorBoundary featureName={t('ফলন পূর্বাভাস', 'Projected Yield')}>
            <SeasonalYieldCard crop={selectedCrop} district={selectedRegion} lockedSeason={selectedSeason} suppliedReport={report!} compact />
          </ErrorBoundary>
          </div>

          <div className="order-1 lg:order-none">
            {renderTodaysActions()}
          </div>

          <div className="order-5 lg:order-none">
          <ErrorBoundary featureName={t('কৃষি ঝুঁকি ও পরামর্শ', 'Advisory & Risks')}>
            <AdvisoryRisksCard
              crop={selectedCrop}
              region={selectedRegion}
              season={selectedSeason}
              yieldVal={displayedYield}
              variety={selectedVariety}
              warningCount={fieldWarnings.warningCount}
            />
          </ErrorBoundary>
          </div>
        </div>

        {/* RIGHT COLUMN (lg:col-span-3): Field Risks & Warnings + Next 7 Days Weather + Vegetation Health + Historical link */}
        <div className="contents lg:col-span-3 lg:flex lg:flex-col lg:gap-4">
          {/* Active Field Risk Warnings */}
          <div id="field-warnings-section" tabIndex={-1} className="order-2 lg:order-none bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs">
            <div className="flex items-center justify-between gap-2 mb-3.5">
              <div className="flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-amber-600" />
                <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-800">
                  {t('মাঠ পর্যায়ের ঝুঁকি ও সতর্কতা', 'FIELD RISKS & WARNINGS')}
                </h3>
              </div>
            </div>
            <ErrorBoundary featureName={t('মাঠ সতর্কতা', 'Field Warnings')}>
              <WarningCards {...fieldWarnings} />
            </ErrorBoundary>
          </div>

          <div className="order-6 lg:order-none">
            <ErrorBoundary featureName={t('স্যাটেলাইট ভেজিটেশন ইনডেক্স', 'Vegetation & Driver')}>
              <VegetationDriverCard
                region={selectedRegion}
                crop={selectedCrop}
                predictionId={null}
              />
            </ErrorBoundary>
          </div>

          {/* One-Line Community Benchmark Summary with Link to Yield Insights */}
          <div className="order-7 lg:order-none bg-white border border-slate-200/90 rounded-2xl p-4 shadow-xs flex items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2.5 text-slate-700 min-w-0">
              <span className="w-2 h-2 rounded-full bg-emerald-600 shrink-0" />
              <span className="truncate">
                {t(
                  `${selectedRegion} অঞ্চলে ${selectedCrop} এর ঐতিহাসিক ও আঞ্চলিক পরিসংখ্যান বিশ্লেষণ উপলব্ধ।`,
                  `Historical and regional community benchmark available for ${selectedCrop} in ${selectedRegion}.`
                )}
              </span>
            </div>
            <Link
              to={planningPath('/yield-insights',{crop:selectedCrop,region:selectedRegion,season:selectedSeason})}
              className="text-[#004741] hover:text-emerald-800 font-bold shrink-0 flex items-center gap-1 hover:underline"
            >
              <span>{t('ফলন ইনসাইট', 'Yield Insights')}</span>
              <span>→</span>
            </Link>
          </div>
        </div>

        {/* Next 7 Days Weather — full width below the columns so rows stay clear */}
        {selectedRegion && baselineReady && (
          <div className="order-4 lg:order-none lg:col-span-12">
            <ErrorBoundary featureName={t('আগামী ৭ দিনের আবহাওয়া', 'Next 7 Days Weather')}>
              <WeatherForecastCard region={selectedRegion} days={7} onForecast={setWeather} />
            </ErrorBoundary>
          </div>
        )}
      </div>
    );
  };

  const renderSectionPanel = () => {
    switch (activeSection) {
      case 'overview':
        return (
          <div className="space-y-5">
            <ErrorBoundary featureName={t('লাইভ কৃষি সংবাদ', 'Live Agri News')}>
              <LiveAgriNewsTicker selectedDistrict={selectedRegion} />
            </ErrorBoundary>
            {!authLoading && !user ? (
              <div className="bg-white border border-emerald-100 rounded-3xl p-8 sm:p-12 text-center shadow-lg shadow-emerald-950/5 max-w-2xl mx-auto my-8">
                <div className="w-16 h-16 rounded-2xl bg-emerald-50 border border-emerald-200 flex items-center justify-center mx-auto mb-4 text-emerald-800">
                  <ShieldAlert className="w-8 h-8 text-emerald-700" />
                </div>
                <h2 className="text-2xl font-extrabold text-slate-900 tracking-tight">
                  {t('এআই পূর্বাভাস ও পরামর্শ পেতে সাইন ইন করুন', 'Sign In to Access Precision Yield Forecasting')}
                </h2>
                <p className="mt-2 text-sm text-slate-600 max-w-md mx-auto leading-relaxed">
                  {t(
                    'বাংলাদেশের ৬৪টি জেলার মেটা প্রফেট ইয়েল্ড মডেল, স্যাটেলাইট এনডিভিআই এবং এআই এগ্রোনমিক পরামর্শ নিরাপদে ব্যবহারের জন্য লগইন করুন।',
                    'Access validated district-level seasonal planning estimates, vegetation context, and localized agricultural advisories securely.'
                  )}
                </p>
                <div className="mt-6 flex flex-col sm:flex-row items-center justify-center gap-3">
                  <Link
                    to="/login"
                    className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-[#047857] hover:bg-[#065f46] text-white font-semibold text-sm transition shadow-sm"
                  >
                    {t('সাইন ইন করুন', 'Sign In')}
                  </Link>
                  <Link
                    to="/signup"
                    className="w-full sm:w-auto px-6 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 font-semibold text-sm transition shadow-sm"
                  >
                    {t('নতুন একাউন্ট তৈরি করুন', 'Create Account')}
                  </Link>
                </div>
              </div>
            ) : (
              renderOverviewResults()
            )}
          </div>
        );
      case 'my-data':
        return (
          <ProtectedRoute>
            <MyDataPanel />
          </ProtectedRoute>
        );
      case 'profile':
        return (
          <ProtectedRoute>
            <UserProfile />
          </ProtectedRoute>
        );
      case 'admin':
        return (
          <ProtectedRoute requiredRole="admin">
            <AdminPanel />
          </ProtectedRoute>
        );
      default:
        return renderOverviewResults();
    }
  };

  return (
    <div
      className="min-h-screen text-slate-900 flex flex-col antialiased selection:bg-[#047857] selection:text-white"
      style={{
        fontFamily: 'var(--font-sans)',
        backgroundColor: '#F4F6F8',
      }}
    >
      {/* Main Content Area */}
      <main className="flex-1 max-w-[1400px] w-full mx-auto px-4 sm:px-6 py-5">
        {renderSectionPanel()}
      </main>

      {/* Bottom Footer */}
      <footer className="mt-auto border-t border-slate-200 bg-white py-3.5 text-xs text-slate-500">
        <div className="max-w-[1400px] mx-auto px-4 sm:px-6 flex flex-col md:flex-row items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 flex-wrap">
            <span className="font-bold text-slate-800">
              FieldForesight Platform © {new Date().getFullYear()}.
            </span>
            <span>
              Seasonal estimates are compared with held-out historical observations. Not a field-specific guarantee.
            </span>
            <span className="inline-flex items-center text-[10px] font-bold tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
              SEASONAL PLANNING
            </span>
          </div>
          <div className="flex items-center gap-5 text-slate-500 font-medium">
            <Link className="hover:text-emerald-700 transition-colors" to="/security">
              Privacy Shield
            </Link>
            <a className="hover:text-emerald-700 transition-colors" href={apiDocsUrl} target="_blank" rel="noreferrer">
              API Documentation
            </a>
            <span className="text-slate-300">|</span>
            <a
              href="tel:16123"
              className="inline-flex items-center gap-1.5 text-emerald-800 font-bold hover:text-emerald-900 transition-colors"
            >
              <Phone className="w-3.5 h-3.5 text-emerald-700" />
              <span>Farmer Support Helpline: 16123</span>
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default DashboardPage;
