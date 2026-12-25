import api from './client';

export interface WeatherDailyForecast {
  date: string;
  temperature_max: number | null;
  temperature_min: number | null;
  temperature_mean: number | null;
  precipitation_mm: number | null;
  precipitation_probability: number | null;
  humidity_mean: number | null;
  wind_speed_max: number | null;
  wind_band_kmh?: string | null;
  precipitation_outlook?: "indicated" | "none_indicated" | null;
  sample_count?: number | null;
}

export interface WeatherForecastResponse {
  region: string;
  available: boolean;
  daily: WeatherDailyForecast[];
  fetched_at: string;
  source: string;
  is_stale: boolean;
  error?: string;
}

export const fetchWeatherForecast = async (
  region: string,
  days: number = 7,
  signal?: AbortSignal,
): Promise<WeatherForecastResponse> => {
  const res = await api.get<WeatherForecastResponse>('/api/weather/forecast', {
    params: { region, days },
    signal,
    timeout: 60_000,
  });
  return res.data;
};