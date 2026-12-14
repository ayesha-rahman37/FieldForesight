import api from './client';
import type { GeneralCropGuidance } from '../features/forecast/GeneralCropGuidanceCard';

export interface DailyActionEvidence {
  date: string | null;
  variable: string | null;
  value: number | null;
  comparison: string | null;
  threshold: number | string | boolean | null;
}

export interface DailyAction {
  id: string;
  section?: 'main' | 'good_to_know' | string | null;
  category: 'input_waste' | 'post_harvest' | string | null;
  title_bn: string | null;
  title_en: string | null;
  advice_bn: string | null;
  advice_en: string | null;
  why_bn: string | null;
  why_en: string | null;
  priority: number;
  forecast_evidence: DailyActionEvidence[];
  trigger_dates: string[];
  source_doc: string | null;
  verified: boolean;
  verified_by: string | null;
}

export interface DailyActionsResponse {
  actions: DailyAction[];
  general_guidance?: GeneralCropGuidance | null;
  forecast_available: boolean;
  fetched_at: string | null;
  rules_enabled_count: number;
  rules_disabled_count: number;
  message_bn: string | null;
  message_en: string | null;
}

export const fetchDailyActions = async (
  planId?: number | null,
): Promise<DailyActionsResponse> => {
  const response = await api.get<DailyActionsResponse>('/api/daily-actions', {
    params: planId ? { plan_id: planId } : undefined,
  });
  return response.data;
};
