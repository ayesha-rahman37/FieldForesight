import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { CloudRain, Sun, Droplets, Wind, AlertCircle, Clock, RefreshCw } from 'lucide-react';
import { fetchWeatherForecast, type WeatherForecastResponse, type WeatherDailyForecast } from '../../api/weather';
import { getApiErrorMessage } from '../../api/apiError';
import { ErrorState } from '../../components/common/ErrorState';

interface WeatherForecastCardProps {
  region: string;
  days?: number;
}

const DAYS_TO_SHOW = 7;

export const WeatherForecastCard: React.FC<WeatherForecastCardProps> = ({
  region,
  days = 7,
}) => {
  const { t } = useLanguage();
  const [forecast, setForecast] = useState<WeatherForecastResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);

  const loadData = async () => {
    if (!region) return;
    setLoading(true);
    setError(false);
    setErrorDetail(null);
    try {
      const data = await fetchWeatherForecast(region, Math.min(days, 14));
      setForecast(data);
    } catch (err) {
      setError(true);
      setErrorDetail(getApiErrorMessage(err, t('আবহাওয়া লোড করা যায়নি', 'Failed to load weather')));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [region, days]);

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('bn-BD', { weekday: 'short', day: 'numeric', month: 'short' });
  };

  const formatDateEn = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-US', { weekday: 'short', day: 'numeric', month: 'short' });
  };

  const getDisplayDate = (dateStr: string) => {
    return t(formatDate(dateStr), formatDateEn(dateStr));
  };

  if (loading) {
    return (
      <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
        <div className="flex items-center gap-2 mb-4">
          <CloudRain className="w-4 h-4 text-sky-600" />
          <h3 className="text-sm font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('আগামী ৭ দিনের আবহাওয়া', 'NEXT 7 DAYS WEATHER')}
          </h3>
        </div>
        <div className="space-y-3 animate-pulse">
          {[...Array(DAYS_TO_SHOW)].map((_, i) => (
            <div key={i} className="h-14 bg-slate-100 rounded-xl" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !forecast) {
    return (
      <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
        <div className="flex items-center gap-2 mb-4">
          <CloudRain className="w-4 h-4 text-sky-600" />
          <h3 className="text-sm font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('আগামী ৭ দিনের আবহাওয়া', 'NEXT 7 DAYS WEATHER')}
          </h3>
        </div>
        <ErrorState
          featureName={t('আবহাওয়া পূর্বাভাস', 'Weather Forecast')}
          onRetry={loadData}
        />
        {errorDetail && (
          <p className="text-[11px] text-rose-600 text-center mt-2">{errorDetail}</p>
        )}
      </div>
    );
  }

  if (!forecast.available) {
    return (
      <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
        <div className="flex items-center gap-2 mb-4">
          <CloudRain className="w-4 h-4 text-sky-600" />
          <h3 className="text-sm font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('আগামী ৭ দিনের আবহাওয়া', 'NEXT 7 DAYS WEATHER')}
          </h3>
        </div>
        <div className="text-center py-6">
          <AlertCircle className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <p className="text-sm text-slate-600">
            {t(
              'পূর্বাভাস এখন পাওয়া যাচ্ছে না',
              'Weather forecast is currently unavailable'
            )}
          </p>
          {forecast.error && (
            <p className="text-[11px] text-slate-400 mt-1">{forecast.error}</p>
          )}
          <button
            onClick={loadData}
            className="mt-3 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-sky-700 bg-sky-50 border border-sky-200 hover:bg-sky-100 transition cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{t('পুনরায় চেষ্টা করুন', 'Try Again')}</span>
          </button>
        </div>
      </div>
    );
  }

  const displayDays = forecast.daily.slice(0, DAYS_TO_SHOW);
  const backupOnly = forecast.source === "7timer";

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs">
      <div className="flex items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-2">
          <CloudRain className="w-4 h-4 text-sky-600" />
          <h3 className="text-sm font-bold uppercase tracking-[0.06em] text-slate-800">
            {t('আগামী ৭ দিনের আবহাওয়া', 'NEXT 7 DAYS WEATHER')}
          </h3>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
          <Clock className="w-3.5 h-3.5" />
          <span>
            {t(
              `আপডেট: ${new Date(forecast.fetched_at).toLocaleTimeString('bn-BD', { hour: '2-digit', minute: '2-digit' })}`,
              `Updated: ${new Date(forecast.fetched_at).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })}`
            )}
          </span>
          {forecast.is_stale && (
            <span className="px-1.5 py-0.5 rounded bg-amber-100 border border-amber-300 text-amber-800 text-[9px] font-bold">
              {t('পুরনো (Stale)', 'Stale')}
            </span>
          )}
        </div>
      </div>

      {backupOnly && (
        <p className="mb-3 text-xs text-slate-600">
          {t('বিকল্প উৎস 7Timer!: শুধু সর্বোচ্চ ও সর্বনিম্ন তাপমাত্রা। বৃষ্টি, আর্দ্রতা ও বাতাসের তথ্য নেই।',
             '7Timer! backup: daily high and low only. Rain, humidity and wind are unavailable.')}
        </p>
      )}
      <div className="space-y-2.5">
        {displayDays.map((day: WeatherDailyForecast, idx: number) => (
          <div
            key={day.date}
            className={`px-4 py-3.5 rounded-xl border flex items-center gap-4 transition ${
              idx === 0
                ? 'bg-sky-50/50 border-sky-200'
                : 'bg-white hover:border-slate-300 border-slate-200'
            }`}
          >
            <div className="w-28 sm:w-36 shrink-0 text-center">
              <div className="text-sm font-bold text-slate-800">{getDisplayDate(day.date)}</div>
              <div className="text-[11px] text-slate-500">{idx === 0 ? t('আজ', 'Today') : ''}</div>
            </div>

            <div className="flex-1 flex flex-wrap items-center justify-between gap-x-6 gap-y-1.5 text-sm">
              <div className="flex items-center gap-1.5 text-slate-700">
                <Sun className="w-4 h-4 text-amber-500" />
                <span>
                  {day.temperature_max !== null ? `${day.temperature_max}°` : '—'}{' '}
                  {t('/', '/')}{' '}
                  {day.temperature_min !== null ? `${day.temperature_min}°` : '—'}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-700">
                <Droplets className="w-4 h-4 text-sky-500" />
                <span>
                  {day.precipitation_probability !== null ? `${day.precipitation_probability}%` : '—'}{' '}
                  {t('বর্ষা', 'Rain')}
                </span>
                {day.precipitation_mm !== null && day.precipitation_mm > 0 && (
                  <span className="text-[11px] text-sky-600">({day.precipitation_mm}mm)</span>
                )}
              </div>

              <div className="flex items-center gap-1.5 text-slate-700">
                <Wind className="w-4 h-4 text-emerald-500" />
                <span>
                  {day.humidity_mean !== null ? `${day.humidity_mean}%` : '—'}{' '}
                  {t('আর্দ্রতা', 'Humidity')}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-700 shrink-0">
                <Wind className="w-4 h-4 text-violet-500 rotate-90" />
                <span>
                  {day.wind_speed_max !== null ? `${day.wind_speed_max}` : '—'}{' '}
                  {t('কিমি/ঘণ্টা', 'km/h')}
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 p-3 rounded-xl bg-slate-50/50 border border-slate-200/60 flex items-center gap-2 text-[10px] text-slate-600">
        <AlertCircle className="w-4 h-4 text-amber-500 shrink-0" />
        <span className="leading-snug">
          <strong className="font-medium text-slate-700">
            {t('দ্রষ্টব্য:', 'Note:')}
          </strong>{' '}
          {t(
            'পূর্বাভাস নিশ্চিত নয়। স্থানীয় আবহাওয়া অফিসের তথ্য অনুসরণ করুন।',
            'Forecast is not certain. Please follow local weather office updates.'
          )}
        </span>
      </div>

      <div className="mt-2 text-[10px] text-slate-400 text-right">
        {t(
          `উৎস: ${forecast.source} | আঞ্চলিক: ${forecast.region}`,
          `Source: ${forecast.source} | Region: ${forecast.region}`
        )}
      </div>
    </div>
  );
};
