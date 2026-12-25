import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { CloudRain, Sun, Droplets, Wind, AlertCircle, Clock, RefreshCw } from 'lucide-react';
import { fetchWeatherForecast, type WeatherForecastResponse, type WeatherDailyForecast } from '../../api/weather';
import { getApiErrorMessage } from '../../api/apiError';
import { ErrorState } from '../../components/common/ErrorState';

interface WeatherForecastCardProps {
  region: string;
  days?: number;
  onForecast?: (forecast: WeatherForecastResponse) => void;
}

const DAYS_TO_SHOW = 7;
const DHAKA_ZONE = 'Asia/Dhaka';
const dhakaDateParts = new Intl.DateTimeFormat('en-GB', {
  timeZone: DHAKA_ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
});

const dhakaToday = () => {
  const parts = Object.fromEntries(dhakaDateParts.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  return [parts.year, parts.month, parts.day].join('-');
};

export const WeatherForecastCard: React.FC<WeatherForecastCardProps> = ({
  region,
  days = 7,
  onForecast,
}) => {
  const { t } = useLanguage();
  const forecastDays = Math.min(Math.max(days, 1), DAYS_TO_SHOW);
  const [forecast, setForecast] = useState<WeatherForecastResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0);
  const [loadedKey, setLoadedKey] = useState('');
  const requestKey = JSON.stringify([region, forecastDays, attempt]);

  useEffect(() => {
    if (!region) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchWeatherForecast(region, forecastDays, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) { setForecast(data); onForecast?.(data); }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadedKey(requestKey);
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [region, forecastDays, requestKey, onForecast]);

  const loadData = () => setAttempt((current) => current + 1);
  const today = dhakaToday();
  const getDisplayDate = (dateStr: string) => new Date(dateStr + 'T00:00:00Z')
    .toLocaleDateString(t('bn-BD', 'en-US'), {
      timeZone: DHAKA_ZONE, weekday: 'short', day: 'numeric', month: 'short',
    });
  const getUpdatedTime = (timestamp: string) => {
    // Compatibility with old API responses that omitted the UTC offset.
    const instant = new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(timestamp) ? timestamp : timestamp + 'Z');
    return Number.isNaN(instant.getTime()) ? '—' : instant.toLocaleString(t('bn-BD', 'en-US'), {
      timeZone: DHAKA_ZONE, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  };
  const displayDays = forecast?.daily.filter((day) => day.date >= today).slice(0, forecastDays) ?? [];

  if (!region) return null;

  if (loading || loadedKey !== requestKey) {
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
    const errorDetail = error ? getApiErrorMessage(error, t('আবহাওয়া লোড করা যায়নি', 'Failed to load weather')) : null;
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

  if (!forecast.available || displayDays.length === 0) {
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

  const backupOnly = forecast.source === "7timer";
  const civilBackup = forecast.source === "7timer-civil";
  const sourceLabel = civilBackup ? '7Timer! CIVIL' : backupOnly ? '7Timer!' : forecast.source === 'open-meteo' ? 'Open-Meteo' : forecast.source;
  const hasHorizonGap = displayDays.length < forecastDays;
  const missingFields = !backupOnly && !civilBackup && displayDays.some((day) => (
    day.temperature_min == null || day.temperature_max == null || day.precipitation_probability == null
    || day.precipitation_mm == null || day.humidity_mean == null || day.wind_speed_max == null
  ));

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
            {t('সংগ্রহের সময়:', 'Fetched:')} {getUpdatedTime(forecast.fetched_at)} {t('(ঢাকা)', '(Dhaka)')}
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
      {civilBackup && (
        <p className="mb-3 text-xs text-slate-600">
          {t("7Timer! CIVIL বিকল্প পূর্বাভাস: ৩ ঘণ্টার নমুনা থেকে তাপমাত্রা ও আর্দ্রতা, বাতাসের পরিসর ও বৃষ্টিপাতের সংকেত। সম্ভাবনার শতাংশ বা বৃষ্টির সঠিক মিলিমিটার নেই। আংশিক দিন চিহ্নিত।",
             "7Timer! CIVIL backup: 3-hour forecast samples for temperature and humidity, wind bands and precipitation outlook. Rain probability and exact totals are unavailable. Partial days are marked.")}
        </p>
      )}
      {hasHorizonGap && (
        <p className="mb-3 text-xs text-amber-800">
          {t(
            "অনুরোধ করা সব দিনের তথ্য পাওয়া যায়নি। শুধু পাওয়া দিনগুলো দেখানো হচ্ছে।",
            "The provider did not return every requested day. Only available dates are shown.",
          )}
        </p>
      )}
      {missingFields && (
        <p className="mb-3 text-xs text-slate-600">
          {t('ড্যাশ (—) মানে তথ্য পাওয়া যায়নি, শূন্য নয়।', 'A dash (—) means unavailable, not zero.')}
        </p>
      )}
      <div className="space-y-2.5">
        {displayDays.map((day: WeatherDailyForecast) => (
          <div
            key={day.date}
            className={`px-4 py-3.5 rounded-xl border flex items-center gap-4 transition ${
              day.date === today
                ? 'bg-sky-50/50 border-sky-200'
                : 'bg-white hover:border-slate-300 border-slate-200'
            }`}
          >
            <div className="w-28 sm:w-36 shrink-0 text-center">
              <div className="text-sm font-bold text-slate-800">{getDisplayDate(day.date)}</div>
              <div className="text-[11px] text-slate-500">{day.date === today ? t('আজ', 'Today') : ''}{civilBackup && day.sample_count != null && day.sample_count < 8 ? ` ${t('(আংশিক)', '(partial)')}` : ''}</div>
            </div>

            <div className="flex-1 flex flex-wrap items-center justify-between gap-x-6 gap-y-1.5 text-sm">
              <div className="flex items-center gap-1.5 text-slate-700">
                <Sun className="w-4 h-4 text-amber-500" />
                <span>
                  {day.temperature_max !== null ? `${day.temperature_max}°C` : '—'}{' '}
                  {t('/', '/')}{' '}
                  {day.temperature_min !== null ? `${day.temperature_min}°C` : '—'}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-700">
                <Droplets className="w-4 h-4 text-sky-500" />
                <span>
                  {civilBackup
                    ? day.precipitation_outlook === 'indicated'
                      ? t('বৃষ্টিপাতের সংকেত', 'Precipitation indicated')
                      : day.precipitation_outlook === 'none_indicated'
                        ? t('বৃষ্টিপাতের সংকেত নেই', 'No precipitation indicated')
                        : '—'
                    : <>{day.precipitation_probability !== null ? `${day.precipitation_probability}%` : '—'}{' '}{t('বৃষ্টির সম্ভাবনা', 'Chance of rain')}</>}
                </span>
                {day.precipitation_mm !== null && (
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
                  {civilBackup ? day.wind_band_kmh ?? '—' : day.wind_speed_max !== null ? `${day.wind_speed_max}` : '—'}{' '}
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
            'এটি জেলার পূর্বাভাস, আপনার জমির মাপ নয়। মাঠের কাজের আগে স্থানীয় আবহাওয়া অফিসের তথ্য দেখুন।',
            'District-level forecast, not a field measurement. Check local weather office updates before field work.'
          )}
        </span>
      </div>

      <div className="mt-2 text-[10px] text-slate-400 text-right">
        {civilBackup && <a className="underline mr-2" href="https://www.7timer.info/doc.php" target="_blank" rel="noreferrer">7Timer! CIVIL</a>}
        {t(
          `উৎস: ${sourceLabel} | জেলা: ${forecast.region}`,
          `Source: ${sourceLabel} | Region: ${forecast.region}`
        )}
      </div>
    </div>
  );
};
