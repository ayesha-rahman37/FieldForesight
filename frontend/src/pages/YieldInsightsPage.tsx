import React, { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';
import { fetchCrops, fetchRegions } from '../api/auth';
import { Skeleton } from '../components/common/SkeletonLoader';
import api from '../api/client';
import { SeasonalYieldCard } from '../features/forecast/SeasonalYieldCard';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import {

  RefreshCw,

  AlertCircle,
  Sparkles,
} from 'lucide-react';

interface HistoricalDataResponse {
  years: number[];
  rainfall?: number[];
  yield: number[];
  source_type?: string;
}

export const YieldInsightsPage: React.FC = () => {
  const { t } = useLanguage();
  const location = useLocation();

  const queryParams = new URLSearchParams(location.search);
  const initialCropQuery = queryParams.get('crop') || '';
  const initialRegionQuery = queryParams.get('region') || '';

  // Dropdown lists
  const [crops, setCrops] = useState<string[]>([]);
  const [regions, setRegions] = useState<string[]>([]);

  // Selected crop & region for Historical Trends
  const [selectedCrop, setSelectedCrop] = useState<string>(initialCropQuery || 'Wheat');
  const [selectedRegion, setSelectedRegion] = useState<string>(initialRegionQuery || 'Dhaka');

  // Section 1: Historical Data
  const [historicalData, setHistoricalData] = useState<HistoricalDataResponse | null>(null);
  const [loadingHistory, setLoadingHistory] = useState<boolean>(true);
  const [historyError, setHistoryError] = useState<boolean>(false);

  // Load Crops and Regions
  useEffect(() => {
    Promise.all([fetchCrops(), fetchRegions()])
      .then(([cList, rList]) => {
        setCrops(cList);
        setRegions(rList);
        if (!initialCropQuery && cList.length > 0) {
          setSelectedCrop(cList.includes('Wheat') ? 'Wheat' : cList[0]);
        }
        if (!initialRegionQuery && rList.length > 0) {
          setSelectedRegion(rList.includes('Dhaka') ? 'Dhaka' : rList[0]);
        }
      })
      .catch((err) => {
        console.warn('Failed to load crops/regions list:', err);
      });
  }, [initialCropQuery, initialRegionQuery]);

  // Fetch Section 1: Historical Trend Data
  const loadHistoricalTrend = async (c = selectedCrop, r = selectedRegion) => {
    if (!c || !r) return;
    setLoadingHistory(true);
    setHistoryError(false);
    try {
      const res = await api.get<HistoricalDataResponse>('/api/historical-data', {
        params: { crop: c, region: r },
      });
      setHistoricalData(res.data);
    } catch {
      setHistoryError(true);
      setHistoricalData(null);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    if (selectedCrop && selectedRegion) {
      void loadHistoricalTrend(selectedCrop, selectedRegion);
    }
  }, [selectedCrop, selectedRegion]);

  // Format historical chart data
  const chartData =
    historicalData?.years && historicalData?.yield
      ? historicalData.years.map((yr, idx) => ({
          year: yr,
          yield: Number(historicalData.yield[idx]?.toFixed(2) ?? 0),
          rainfall: historicalData.rainfall ? historicalData.rainfall[idx] : undefined,
        }))
      : [];

  return (
    <div
      className="min-h-screen text-slate-900 pb-12 antialiased selection:bg-[#004741] selection:text-white"
      style={{
        fontFamily: 'var(--font-sans)',
        backgroundColor: '#F4F6F8',
      }}
    >
      {/* Main Content */}
      <main className="max-w-[1400px] mx-auto px-4 sm:px-6 py-5 space-y-5">
        <SeasonalYieldCard crop={selectedCrop} district={selectedRegion} />
        {/* Compact Title Row */}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900">
              {t('ফলন ইনসাইটস', 'Yield Insights')}
            </h1>
            <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
              <Sparkles className="w-3 h-3 text-emerald-600" />
              {t('নতুন ডেটাসেট', 'Current Dataset')}
            </span>
          </div>
          <p className="text-xs text-slate-500 hidden sm:block">
            {t('নতুন ডেটাসেটের ফলন ও মৌসুমি অনুমান।', 'Observed yields and seasonal estimates from the current dataset.')}
          </p>
        </div>

        {/* ========================================================= */}
        {/* SECTION 1: Historical Yield Trend                         */}
        {/* ========================================================= */}
        <section className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-7 shadow-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100">
            <div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#004741]" />
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900">
                  {t('ঐতিহাসিক ফলন', 'Historical Yield Trend')}
                </h2>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                {t(
                  `${selectedRegion} অঞ্চলে ${selectedCrop} ফসলের বাৎসরিক ফলন বৃদ্ধি/হ্রাস সূচক (টন/হেক্টর)`,
                  `Annual yield dynamics for ${selectedCrop} in ${selectedRegion} District (ton/hectare)`
                )}
              </p>
            </div>

            {/* Crop & Region Selectors */}
            <div className="flex items-center gap-2.5 flex-wrap">
              <select
                value={selectedCrop}
                onChange={(e) => setSelectedCrop(e.target.value)}
                className="h-9 px-3 text-xs font-semibold rounded-lg border border-slate-200 bg-slate-50 text-slate-800 outline-none focus:ring-2 focus:ring-[#004741]"
              >
                {crops.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>

              <select
                value={selectedRegion}
                onChange={(e) => setSelectedRegion(e.target.value)}
                className="h-9 px-3 text-xs font-semibold rounded-lg border border-slate-200 bg-slate-50 text-slate-800 outline-none focus:ring-2 focus:ring-[#004741]"
              >
                {regions.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={() => void loadHistoricalTrend(selectedCrop, selectedRegion)}
                className="p-2 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition"
                title={t('পুনরায় লোড', 'Reload')}
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="mt-5">
            {loadingHistory ? (
              <div className="h-64 flex items-center justify-center">
                <Skeleton width="100%" height="240px" borderRadius="12px" />
              </div>
            ) : historyError || chartData.length === 0 ? (
              <div className="h-56 flex flex-col items-center justify-center text-center p-6 bg-slate-50 rounded-xl border border-dashed border-slate-200 space-y-2">
                <AlertCircle className="w-7 h-7 text-slate-400" />
                <p className="text-xs font-bold text-slate-700">
                  {t('পর্যাপ্ত ঐতিহাসিক তথ্য পাওয়া যায়নি।', 'Insufficient historical records available for this crop and region.')}
                </p>
                <p className="text-[11px] text-slate-500">
                  {t('অনুগ্রহ করে অন্য কোনো ফসল বা জেলা নির্বাচন করুন।', 'Please select a different crop or district.')}
                </p>
              </div>
            ) : (
              <div>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData} margin={{ top: 10, right: 20, left: -10, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="year" stroke="#64748B" fontSize={11} tickLine={false} />
                      <YAxis stroke="#64748B" fontSize={11} tickLine={false} unit=" t/ha" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0F172A',
                          borderRadius: '8px',
                          color: '#FFFFFF',
                          fontSize: '11px',
                          border: 'none',
                        }}
                        formatter={(val: any) => [`${val} t/ha`, t('ফলন', 'Yield')]}
                        labelFormatter={(label: any) => `${t('বছর', 'Year')}: ${label}`}
                      />
                      <Line
                        type="monotone"
                        dataKey="yield"
                        stroke="#004741"
                        strokeWidth={2.8}
                        dot={{ fill: '#004741', r: 4 }}
                        activeDot={{ r: 6, fill: '#10B981' }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="mt-3 flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t('নতুন ডেটাসেট: অন্তর্ভুক্ত মৌসুমগুলোর জমির পরিমাণ অনুযায়ী গড়।', 'Current dataset: area-weighted yield across the seasons included each year.')}</span>
                  <span className="font-mono text-emerald-800 font-bold">
                    Latest: {chartData[chartData.length - 1]?.yield} t/ha ({chartData[chartData.length - 1]?.year})
                  </span>
                </div>
              </div>
            )}
          </div>
        </section>

        {/* ========================================================= */}
        </main>
    </div>
  );
};

export default YieldInsightsPage;
