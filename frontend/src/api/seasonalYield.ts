import api from './client';
import { matchesSeasonalLocation } from './seasonalCoverage';

export type SeasonalForecast = {
  crop: string; season: string; district: string; year: number;
  yield_t_ha: number; trained_yield_t_ha: number;
};

export type SeasonalReport = {
  forecasts: SeasonalForecast[];
  selected_model: string; trained_model: string;
  train_years: number[]; test_years: number[]; train_rows: number; test_rows: number;
  unmatched_test_rows: number;
  test_metrics: Record<string, {mae: number; rmse: number}>;
};

export type PlanningSelection = { crop: string; region: string; season: string };
const key = (userId: number) => 'fieldforesight_planning_selection:' + userId;
export function readPlanningSelection(userId?: number): Partial<PlanningSelection> {
  try { return userId ? JSON.parse(sessionStorage.getItem(key(userId)) || '{}') : {}; }
  catch { return {}; }
}
export function storePlanningSelection(userId: number | undefined, selection: PlanningSelection) {
  try { if (userId) sessionStorage.setItem(key(userId), JSON.stringify(selection)); } catch { /* Selectors still work without storage. */ }
}
export function planningPath(path: string, selection: Partial<PlanningSelection>): string {
  const q = new URLSearchParams();
  for (const name of ['crop','region','season'] as const) {
    if (selection[name]) q.set(name, selection[name]!);
  }
  return q.size ? path + '?' + q.toString() : path;
}
export function selectionFromSearch(search: string): Partial<PlanningSelection> {
  const params = new URLSearchParams(search);
  return {crop: params.get('crop') || undefined, region: params.get('region') || undefined, season: params.get('season') || undefined};
}
export function matchingSeasonalForecasts(report: SeasonalReport, crop: string, district: string): SeasonalForecast[] {
  return report.forecasts.filter(f => matchesSeasonalLocation(f, crop, district));
}
export function findSeasonalForecast(report: SeasonalReport, {crop, region, season}: PlanningSelection): SeasonalForecast | undefined {
  return matchingSeasonalForecasts(report,crop,region).find(f => f.season.toLowerCase() === season.toLowerCase());
}
export async function fetchSeasonalReport(signal?: AbortSignal): Promise<SeasonalReport> {
  return (await api.get<SeasonalReport>('/api/seasonal-yield',{signal,timeout:60_000})).data;
}

export type HistoricalObservation = { year: number; yield_t_ha: number; seasonCount: number | null };
export async function fetchLatestHistoricalObservation(crop: string, region: string, signal?: AbortSignal): Promise<HistoricalObservation | null> {
  const {data} = await api.get<{years: number[];yield: number[];season_counts?:number[]}>('/api/historical-data',{params:{crop,region},signal});
  let best: HistoricalObservation | null = null;
  for (let i=0; i<data.years.length; i++) {
    const year = data.years[i], yield_t_ha = data.yield[i];
    if (Number.isFinite(year) && Number.isFinite(yield_t_ha) && (!best || year>best.year)) {
      best = {year,yield_t_ha,seasonCount:data.season_counts?.[i] ?? null};
    }
  }
  return best;
}
