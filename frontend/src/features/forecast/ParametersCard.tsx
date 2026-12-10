import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { Play, Clock, Hourglass, Calendar, AlertCircle, Info } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { createCropPlan, updateCropPlan, type CropPlanResponse } from '../../api/dataOwnership';
import { getApiErrorMessage } from '../../api/apiError';
import { getDhakaTodayISO, parseISODateLocal, addDaysISO } from '../../utils/dhakaDate';

export interface VarietyItem {
  id: number;
  crop: string;
  variety_code: string;
  name_en: string;
  name_bn: string;
  variety_type: string;
  yield_coefficient: number;
  potential_yield_min?: number;
  potential_yield_max?: number;
  maturity_days?: number;
  season?: string;
  stress_tolerance?: string;
  description_bn?: string;
  description_en?: string;
  is_recommended: boolean;
}

interface ParametersCardProps {
  crops: string[];
  regions: string[];
  selectedCrop: string;
  selectedRegion: string;
  selectedSeason: string;
  selectedCroppingType: string;
  selectedVariety: string;
  onCropChange: (crop: string) => void;
  onRegionChange: (region: string) => void;
  onSeasonChange: (season: string) => void;
  onCroppingTypeChange: (croppingType: string) => void;
  onVarietyChange: (variety: string) => void;
  onRunForecast: () => void;
  onPlanSaved?: (plan: CropPlanResponse | null) => void;
  loading: boolean;
}

const CROP_LABELS: Record<string, string> = {
  Rice: 'Rice (ধান) — Oryza sativa',
  Wheat: 'Wheat (গম) — Triticum aestivum',
  Maize: 'Maize (ভুট্টা) — Zea mays',
  Potato: 'Potato (আলু) — Solanum tuberosum',
  Jute: 'Jute (পাট) — Corchorus olitorius',
  Mustard: 'Mustard (সরিষা) — Brassica juncea',
  Lentil: 'Lentil (মসুর) — Lens culinaris',
};

const SEASONS_BY_CROP: Record<string, string[]> = {
  Rice: ['Aus', 'Aman', 'Boro'],
  Maize: ['Rabi', 'Kharif'],
  Wheat: ['Rabi'],
  Potato: ['Rabi'],
  Mustard: ['Rabi'],
  Lentil: ['Rabi'],
  Jute: ['Kharif'],
};

const SEASON_LABELS: Record<string, string> = {
  Aus: 'Aus (আউশ)',
  Aman: 'Aman (আমান)',
  Boro: 'Boro (বোরো)',
  Rabi: 'Rabi (রবি)',
  Kharif: 'Kharif (খরিফ)',
};

const REGION_AGROZONE_LABELS: Record<string, string> = {
  Dhaka: 'Dhaka (ঢাকা) — Central Agrozone',
  Rangpur: 'Rangpur (রংপুর) — Northern Agrozone',
  Rajshahi: 'Rajshahi (রাজশাহী) — Barind Agrozone',
  Bogura: 'Bogura (বগুড়া) — Karatoya Floodplain',
  Dinajpur: 'Dinajpur (দিনাজপুর) — Himalayan Piedmont',
  Mymensingh: 'Mymensingh (ময়মনসিংহ) — Old Brahmaputra',
  Sylhet: 'Sylhet (সিলেট) — Surma-Kushiara Basin',
  Khulna: 'Khulna (খুলনা) — Ganges Tidal Floodplain',
  Barishal: 'Barishal (বরিশাল) — Southern Delta Zone',
  Chattogram: 'Chattogram (চট্টগ্রাম) — Coastal Chittagong',
  Cumilla: 'Cumilla (কুমিল্লা) — Meghna Estuarine',
  Jashore: 'Jashore (যশোর) — High Ganges River',
  Faridpur: 'Faridpur (ফরিদপুর) — Low Ganges Basin',
  Pabna: 'Pabna (পাবনা) — Lower Purnabhaba',
  Sirajganj: 'Sirajganj (সিরাজগঞ্জ) — Active Brahmaputra',
  Tangail: 'Tangail (টাঙ্গাইল) — Young Brahmaputra',
  Munshiganj: 'Munshiganj (মুন্সীগঞ্জ) — Arial Bil Basin',
};

const ChevronDown = () => (
  <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center px-3 text-slate-400">
    <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
      <path d="M19 9l-7 7-7-7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  </div>
);

export const ParametersCard: React.FC<ParametersCardProps> = ({
  crops,
  regions,
  selectedCrop,
  selectedRegion,
  selectedSeason,
  selectedCroppingType,
  selectedVariety,
  onCropChange,
  onRegionChange,
  onSeasonChange,
  onCroppingTypeChange,
  onVarietyChange,
  onRunForecast,
  onPlanSaved,
  loading,
}) => {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [varieties, setVarieties] = useState<VarietyItem[]>([]);
  const [loadingVarieties, setLoadingVarieties] = useState<boolean>(false);
  const [sowingDate, setSowingDate] = useState<string>('');
  const [sowingDateError, setSowingDateError] = useState<string>('');
  const [savingPlan, setSavingPlan] = useState<boolean>(false);
  const [savedPlan, setSavedPlan] = useState<CropPlanResponse | null>(null);
  const [showLoginPrompt, setShowLoginPrompt] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    if (!selectedCrop) {
      setVarieties([]);
      return;
    }

    setLoadingVarieties(true);
    api
      .get<VarietyItem[]>('/api/varieties', { params: { crop: selectedCrop } })
      .then((res) => {
        if (active) {
          setVarieties(res.data);
          if (res.data.length > 0) {
            const hasMatch = res.data.some(
              (v) => v.variety_code === selectedVariety || v.name_en === selectedVariety
            );
            if (!hasMatch) {
              onVarietyChange(res.data[0].variety_code);
            }
          }
        }
      })
      .catch((err) => {
        console.warn('Failed to fetch dynamic varieties:', err);
      })
      .finally(() => {
        if (active) setLoadingVarieties(false);
      });

    return () => {
      active = false;
    };
  }, [selectedCrop]);

  const activeVarietyInfo = varieties.find(
    (v) => v.variety_code === selectedVariety || v.name_en === selectedVariety
  );

  const validateSowingDate = (dateStr: string): string => {
    if (!dateStr) return '';
    const selected = parseISODateLocal(dateStr);
    const today = parseISODateLocal(getDhakaTodayISO());
    const maxFuture = new Date(today);
    maxFuture.setDate(today.getDate() + 30);

    if (selected > maxFuture) {
      return t('বপনের তারিখ আজ থেকে ৩০ দিনের বেশি ভবিষ্যতে হতে পারে না', 'Sowing date cannot be more than 30 days in the future');
    }

    // Check lower bound based on maturity days (maturity + 30 days ago)
    const maturityDays = activeVarietyInfo?.maturity_days;
    if (maturityDays) {
      const minDate = new Date(today);
      minDate.setDate(today.getDate() - (maturityDays + 30));
      if (selected < minDate) {
        return t(
          `বপনের তারিখ খুব পুরনো (মেয়াদে ${maturityDays + 30} দিনের বেশি পুরনো)`,
          `Sowing date is too old (more than ${maturityDays + 30} days ago)`
        );
      }
    }

    return '';
  };

  const handleSowingDateChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setSowingDate(value);
    const error = validateSowingDate(value);
    setSowingDateError(error);
    if (!error && savedPlan) {
      setSavedPlan(null); // Clear saved plan when date changes
    }
  };

  const handleSaveCropPlan = async () => {
    if (!selectedCrop || !selectedRegion || !selectedVariety || !sowingDate) {
      return;
    }

    const error = validateSowingDate(sowingDate);
    if (error) {
      setSowingDateError(error);
      return;
    }

    if (!user) {
      setShowLoginPrompt(true);
      return;
    }

    setSavingPlan(true);
    try {
      const plan = await createCropPlan({
        crop: selectedCrop,
        district: selectedRegion,
        variety_code: selectedVariety,
        sowing_date: sowingDate,
        is_active: true,
      });
      setSavedPlan(plan);
      onPlanSaved?.(plan);
      setShowLoginPrompt(false);
    } catch (err: any) {
      const msg = getApiErrorMessage(err, t('পরিকল্পনা সংরক্ষণ করা যায়নি', 'Failed to save crop plan'));
      setSowingDateError(msg);
    } finally {
      setSavingPlan(false);
    }
  };

  const handleHarvestedToggle = async () => {
    if (!savedPlan || savingPlan) return;
    setSavingPlan(true);
    try {
      const todayIso = getDhakaTodayISO();
      const updated = await updateCropPlan(savedPlan.id, {
        harvested_at: savedPlan.harvested_at ? null : todayIso,
      });
      setSavedPlan(updated);
      onPlanSaved?.(updated);
    } catch (err: any) {
      const msg = getApiErrorMessage(err, t('হালনাগাদ করা যায়নি', 'Failed to update crop plan'));
      setSowingDateError(msg);
    } finally {
      setSavingPlan(false);
    }
  };

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-5 shadow-xs">
      {/* Card Header */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-emerald-600" />
          <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('প্যারামিটারস ও জাত নির্বাচন', 'PARAMETERS & VARIETY SELECTION')}
          </h3>
        </div>
        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          STEP 01
        </span>
      </div>

      {/* Input Controls */}
      <div className="space-y-3.5">
        {/* Crop Selection */}
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
            Agricultural Crop <span className="text-slate-400 font-normal">(কৃষি ফসল)</span>
          </label>
          <div className="relative">
            <select
              className="w-full h-10 pl-3 pr-9 rounded-lg border border-slate-200 bg-slate-50/70 text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 transition cursor-pointer appearance-none"
              value={selectedCrop}
              onChange={(e) => onCropChange(e.target.value)}
            >
              <option value="">{t('ফসল নির্বাচন করুন', 'Select Crop')}</option>
              {crops.map((c) => (
                <option key={c} value={c}>
                  {CROP_LABELS[c] || c}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </div>

        {/* Division & District */}
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
            Division & District <span className="text-slate-400 font-normal">(বিভাগ ও জেলা)</span>
          </label>
          <div className="relative">
            <select
              className="w-full h-10 pl-3 pr-9 rounded-lg border border-slate-200 bg-slate-50/70 text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 transition cursor-pointer appearance-none"
              value={selectedRegion}
              onChange={(e) => onRegionChange(e.target.value)}
            >
              <option value="">{t('জেলা নির্বাচন করুন', 'Select District')}</option>
              {regions.map((r) => (
                <option key={r} value={r}>
                  {REGION_AGROZONE_LABELS[r] || `${r} — Regional Agrozone`}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </div>

        {/* Season Selection */}
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
            Growing Season <span className="text-slate-400 font-normal">(মৌসুম)</span>
          </label>
          <div className="relative">
            <select
              className="w-full h-10 pl-3 pr-9 rounded-lg border border-slate-200 bg-slate-50/70 text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 transition cursor-pointer appearance-none"
              value={selectedSeason}
              onChange={(e) => onSeasonChange(e.target.value)}
              disabled={!selectedCrop}
            >
              <option value="">{t('মৌসুম নির্বাচন করুন', 'Select Season')}</option>
              {(SEASONS_BY_CROP[selectedCrop] || []).map((season) => (
                <option key={season} value={season}>
                  {SEASON_LABELS[season] || season}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
          <p className="mt-1.5 text-[10px] text-slate-500">
            {t(
              'Seasonal models are trained per crop, district and season.',
              'Seasonal models are trained per crop, district and season.'
            )}
          </p>
        </div>

        {/* Cropping Type Selection */}
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
            Cropping Type <span className="text-slate-400 font-normal">(চাষের ধরন)</span>
          </label>
          <div className="relative">
            <select
              className="w-full h-10 pl-3 pr-9 rounded-lg border border-slate-200 bg-slate-50/70 text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 transition cursor-pointer appearance-none"
              value={selectedCroppingType}
              onChange={(e) => onCroppingTypeChange(e.target.value)}
            >
              <option value="single">{t('একক চাষ', 'Single')}</option>
              <option value="intercrop">{t('মিশ্র চাষ (আন্তঃ)', 'Intercrop')}</option>
              <option value="rotation">{t('শস্য পর্যায়', 'Rotation')}</option>
            </select>
            <ChevronDown />
          </div>
        </div>

        {/* Certified Seed Variety */}
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block text-[11px] font-semibold text-slate-600">
              Certified Seed Variety <span className="text-slate-400 font-normal">(অনুমোদিত বীজ জাত)</span>
            </label>
            {loadingVarieties && (
              <span className="text-[10px] text-emerald-700 animate-pulse font-medium">
                {t('লোড হচ্ছে...', 'loading...')}
              </span>
            )}
          </div>
          <div className="relative">
            <select
              className="w-full h-10 pl-3 pr-9 rounded-lg border border-slate-200 bg-slate-50/70 text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 transition cursor-pointer appearance-none"
              value={selectedVariety}
              onChange={(e) => onVarietyChange(e.target.value)}
            >
              {varieties.length > 0 ? (
                varieties.map((v) => (
                  <option key={v.variety_code} value={v.variety_code}>
                    {v.name_en} — {v.name_bn || 'বাংলাদেশ কৃষি গবেষণা'}
                  </option>
                ))
              ) : (
                <>
                  <option value="HYV">Standard HYV — বাংলাদেশ কৃষি গবেষণা</option>
                  <option value="Local">Local Native Cultivar — দেশি জাত</option>
                </>
              )}
            </select>
            <ChevronDown />
          </div>

          {/* Selected Variety Trait Preview Badge */}
          {selectedCrop && (
            <div className="mt-3 p-2.5 rounded-xl bg-emerald-50/80 border border-emerald-200/90 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-8 h-8 rounded-lg bg-emerald-100 border border-emerald-200 flex items-center justify-center text-emerald-800 shrink-0">
                  <Hourglass className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold text-slate-900 truncate">
                    {activeVarietyInfo ? activeVarietyInfo.name_en : `BARI / BRRI (${selectedVariety})`}
                  </div>
                  <div className="flex items-center gap-1.5 text-[10px] text-emerald-800 font-medium mt-0.5">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="w-3 h-3 text-emerald-600" />
                      Maturity: {activeVarietyInfo?.maturity_days != null ? `${activeVarietyInfo.maturity_days}d` : '—'}
                    </span>
                    <span>•</span>
                    <span className="font-semibold">
                      {activeVarietyInfo?.yield_coefficient != null ? `x${activeVarietyInfo.yield_coefficient.toFixed(2)} coeff` : 'coeff —'}
                    </span>
                  </div>
                </div>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-600/15 text-[10px] font-bold text-emerald-900 border border-emerald-300/80 shrink-0">
                {activeVarietyInfo?.variety_type || 'HYV'}
              </span>
            </div>
          )}
        </div>

        {/* Sowing Date */}
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block text-[11px] font-semibold text-slate-600">
              {t('বপনের তারিখ', 'Sowing Date')} <span className="text-slate-400 font-normal">(Sowing Date)</span>
            </label>
            {savedPlan && (
              <span className="text-[10px] text-emerald-700 font-medium flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                {t('সংরক্ষিত', 'Saved')}
              </span>
            )}
          </div>
          <div className="relative">
            <input
              id="sowing-date-input"
              type="date"
              className={`w-full h-10 pl-3 pr-9 rounded-lg border ${
                sowingDateError
                  ? 'border-rose-300 bg-rose-50 focus:ring-rose-500 focus:border-rose-500'
                  : 'border-slate-200 bg-slate-50/70 focus:ring-emerald-600 focus:border-emerald-600'
              } text-slate-900 text-xs font-semibold transition cursor-pointer`}
              value={sowingDate}
              onChange={handleSowingDateChange}
              max={addDaysISO(getDhakaTodayISO(), 30)}
              disabled={!selectedCrop || !selectedRegion || !selectedVariety}
            />
            {sowingDateError && (
              <div className="absolute inset-y-0 right-0 flex items-center pr-3 text-rose-500">
                <AlertCircle className="w-4 h-4" />
              </div>
            )}
            {!sowingDateError && sowingDate && (
              <div className="absolute inset-y-0 right-0 flex items-center pr-3 text-emerald-500">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                  <path d="M20 6L9 17l-5-5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>
            )}
          </div>
          {sowingDateError && (
            <p className="mt-1 text-[11px] text-rose-600 flex items-center gap-1">
              <AlertCircle className="w-3 h-3" />
              {sowingDateError}
            </p>
          )}

          {/* Save Crop Plan Button */}
          {(selectedCrop && selectedRegion && selectedVariety && sowingDate && !sowingDateError) && (
            <div className="mt-2 flex items-center gap-2">
              <button
                type="button"
                disabled={savingPlan || !user}
                onClick={handleSaveCropPlan}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  user
                    ? 'bg-emerald-600 hover:bg-emerald-700 text-white disabled:opacity-50'
                    : 'bg-slate-200 text-slate-500 cursor-not-allowed'
                }`}
              >
                {savingPlan ? (
                  <>
                    <svg className="animate-spin h-3.5 w-3.5" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                    </svg>
                    {t('সংরক্ষণ হচ্ছে...', 'Saving...')}
                  </>
                ) : (
                  <>
                    <span className="w-3.5 h-3.5">
                      <svg fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                        <path d="M19 21H5a2 2 0 01-2-2V5a2 2 0 012-2h11l5 5v11a2 2 0 01-2 2z" strokeLinecap="round" strokeLinejoin="round" />
                        <path d="M17 21v-5a2 2 0 00-2-2H9" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </span>
                    {t('ফসল পরিকল্পনা সংরক্ষণ করুন', 'Save Crop Plan')}
                  </>
                )}
              </button>
              {!user && (
                <button
                  type="button"
                  onClick={() => setShowLoginPrompt(true)}
                  className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-semibold"
                >
                  {t('লগইন করে সংরক্ষণ করুন', 'Login to Save')}
                </button>
              )}
            </div>
          )}

          {/* Login Prompt */}
          {showLoginPrompt && (
            <div className="mt-2 p-3 rounded-lg bg-blue-50 border border-blue-200 flex items-start gap-2">
              <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
              <div className="text-[11px] text-blue-800">
                <p className="font-medium mb-1">{t('ফসল পরিকল্পনা সংরক্ষণ করতে লগইন করুন', 'Please log in to save your crop plan.')}</p>
                <p>{t('লগইন ছাড়া আপনি এখানে বপনের তারিখ দেখতে পারবেন কিন্তু সংরক্ষণ করতে পারবেন না।', 'Without logging in you can view the sowing date here but cannot save it.')}</p>
              </div>
            </div>
          )}
        </div>

        {/* Saved Plan Display */}
        {savedPlan && (
          <div className="mt-3 p-3 rounded-xl bg-emerald-50/80 border border-emerald-200/90 space-y-2 animate-in fade-in slide-in-from-top-2 duration-200">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-7 h-7 rounded-lg bg-emerald-100 border border-emerald-200 flex items-center justify-center text-emerald-800">
                  <Calendar className="w-3.5 h-3.5" />
                </div>
                <span className="text-xs font-bold text-emerald-900">
                  {t('ফসল পরিকল্পনা সংরক্ষিত', 'Crop Plan Saved')}
                </span>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-600/15 text-[10px] font-bold text-emerald-900 border border-emerald-300/80">
                {savedPlan.season}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="flex items-center gap-1.5 text-emerald-800">
                <Calendar className="w-3.5 h-3.5" />
                <span>
                  <span className="font-medium">{t('আশা করা ফসল কাটনি:', 'Expected Harvest:')}</span>{' '}
                  {savedPlan.expected_harvest_date ? new Date(savedPlan.expected_harvest_date).toLocaleDateString('en-GB') : t('অজানা', 'Unknown')}
                </span>
              </div>
              <div className="flex items-center gap-1.5 text-emerald-800">
                <Clock className="w-3.5 h-3.5" />
                <span>
                  <span className="font-medium">{t('বপন থেকে দিন:', 'Days Since Sowing:')}</span>{' '}
                  {savedPlan.sowing_date > getDhakaTodayISO()
                    ? t('বপনের তারিখ ভবিষ্যতে', 'Sowing date is in the future')
                    : savedPlan.days_since_sowing !== undefined && savedPlan.days_since_sowing !== null
                      ? Math.max(0, savedPlan.days_since_sowing)
                      : t('—', '—')}
                </span>
              </div>
              <div className="flex items-center gap-1.5 text-emerald-800">
                <Hourglass className="w-3.5 h-3.5" />
                <span>
                  <span className="font-medium">{t('ফসল কাটনির দিন:', 'Days to Harvest:')}</span>{' '}
                  {savedPlan.days_to_harvest !== undefined ? savedPlan.days_to_harvest : t('—', '—')}
                </span>
              </div>
              <div className="flex items-center gap-1.5 text-emerald-800">
                <span className="w-3.5 h-3.5">
                  <svg fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                    <path d="M22 11.08V12a10 10 0 11-5.93-9.14" strokeLinecap="round" strokeLinejoin="round" />
                    <path d="M22 4L12 14.01l-3-3" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <span>
                  <span className="font-medium">{t('পূর্বগতি:', 'Progress:')}</span>{' '}
                  {savedPlan.progress_pct != null ? `${savedPlan.progress_pct.toFixed(1)}%` : t('—', '—')}
                </span>
              </div>
            </div>

            {/* Progress Bar */}
            {savedPlan.progress_pct != null && (
              <div className="w-full h-2 bg-emerald-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-emerald-600 rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(savedPlan.progress_pct ?? 0, 100)}%` }}
                />
              </div>
            )}

            {/* Harvested toggle */}
            <div className="pt-1">
              {savedPlan.harvested_at ? (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-emerald-800">
                    {t('কাটা হয়েছে:', 'Harvested:')}{' '}
                    {new Date(savedPlan.harvested_at).toLocaleDateString('en-GB')}
                  </span>
                  <button
                    type="button"
                    disabled={savingPlan}
                    onClick={() => void handleHarvestedToggle()}
                    className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-white border border-emerald-200 text-emerald-800 hover:bg-emerald-100 transition cursor-pointer disabled:opacity-50"
                  >
                    {t('পূর্বাবস্থায় ফিরুন', 'Undo')}
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={savingPlan}
                  onClick={() => void handleHarvestedToggle()}
                  className="px-3 py-1.5 rounded-lg text-[11px] font-semibold bg-emerald-600 hover:bg-emerald-700 text-white transition cursor-pointer disabled:opacity-50"
                >
                  {t('ফসল কেটেছি', 'I harvested')}
                </button>
              )}
            </div>

            {/* Season Override */}
            <div className="pt-1 border-t border-emerald-200/60">
              <label className="block text-[10px] font-medium text-emerald-800 mb-1">
                {t('মৌসুম (পরিবর্তন করতে পারেন):', 'Season (editable):')}
              </label>
              <select
                className="w-full h-8 pl-2 pr-8 rounded-lg border border-emerald-200 bg-white text-slate-900 text-xs font-semibold focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 cursor-pointer appearance-none"
                value={savedPlan.season}
                onChange={(e) => setSavedPlan(savedPlan ? { ...savedPlan, season: e.target.value } : null)}
              >
                {activeVarietyInfo?.season && activeVarietyInfo.season !== 'All' ? (
                  <option value={activeVarietyInfo.season}>{activeVarietyInfo.season}</option>
                ) : (
                  <>
                    <option value="Boro">Boro (বোরো)</option>
                    <option value="Aman">Aman (আমান)</option>
                    <option value="Aus">Aus (আউশ)</option>
                    <option value="Rabi">Rabi (রবি)</option>
                    <option value="Kharif">Kharif (খরিফ)</option>
                  </>
                )}
              </select>
            </div>
          </div>
        )}
      </div>

      {/* Primary Action Button */}
      <div className="mt-4">
        <button
          type="button"
          disabled={!selectedCrop || !selectedRegion || !selectedSeason || loading}
          onClick={onRunForecast}
          className="w-full h-10 bg-[#047857] hover:bg-[#065F46] disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-xs font-bold tracking-wider uppercase flex items-center justify-center gap-2 shadow-xs transition-all active:scale-[0.99]"
        >
          <Play className="w-3.5 h-3.5 fill-white text-white" />
          <span>{loading ? t('চলছে...', 'RUNNING...') : t('পূর্বাভাস ও ঝুঁকি বিশ্লেষণ', 'RUN FORECAST & ADVISORY')}</span>
        </button>

      </div>
    </div>
  );
};
