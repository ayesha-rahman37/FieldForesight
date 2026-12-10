import api from './client';

export interface MyDataResponse {
  profile: {
    username: string;
    email: string;
    role: string;
    name?: string;
    created_at: string;
    region?: string;
  };
  prediction_history: Array<{
    prediction_id: string;
    date: string;
    crop: string;
    region: string;
    variety: string;
    yield_predicted: string;
    lower_bound?: number | null;
    upper_bound?: number | null;
  }>;
  prediction_count?: number;
  saved_preference: {
    last_crop: string | null;
    last_region: string | null;
    updated_at?: string;
  } | null;
  preferences_count?: number;
  crop_plans: CropPlanItem[];
}

export interface CropPlanItem {
  id: number;
  crop: string;
  district: string;
  variety_code: string;
  season: string;
  sowing_date: string;
  expected_harvest_date: string | null;
  harvested_at?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PredictionHistoryRaw {
  id: number;
  crop: string;
  region: string;
  season?: string | null;
  variety: string;
  cropping_type: string;
  predicted_yield: number;
  lower_bound?: number | null;
  upper_bound?: number | null;
  created_at: string | null;
}

export const fetchMyData = async (): Promise<MyDataResponse> => {
  const response = await api.get<MyDataResponse>('/api/data-ownership/my-data');
  return response.data;
};

export const fetchPredictionHistory = async (): Promise<PredictionHistoryRaw[]> => {
  const response = await api.get<PredictionHistoryRaw[]>('/api/predictions/history');
  return response.data;
};

export const deleteData = async (
  dataType: 'profile' | 'prediction_history' | 'preferences' | 'crop_plans' | 'all'
): Promise<{ success: boolean; message: string }> => {
  const response = await api.delete('/api/data-ownership/delete', {
    data: { data_type: dataType },
  });
  return response.data;
};

// Crop Plan API
export interface CropPlanCreate {
  crop: string;
  district: string;
  variety_code: string;
  season?: string;
  sowing_date: string;
  is_active?: boolean;
}

export interface CropPlanUpdate {
  crop?: string;
  district?: string;
  variety_code?: string;
  season?: string;
  sowing_date?: string;
  harvested_at?: string | null;
  is_active?: boolean;
}

export interface CropPlanResponse {
  id: number;
  user_id: number;
  crop: string;
  district: string;
  variety_code: string;
  season: string;
  sowing_date: string;
  expected_harvest_date: string | null;
  harvested_at?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  days_since_sowing?: number | null;
  days_to_harvest?: number | null;
  progress_pct?: number | null;
}

export interface CropPlanListResponse {
  plans: CropPlanResponse[];
  total: number;
}

export const createCropPlan = async (data: CropPlanCreate): Promise<CropPlanResponse> => {
  const response = await api.post<CropPlanResponse>('/api/crop-plan', data);
  return response.data;
};

export const fetchCropPlans = async (activeOnly = true): Promise<CropPlanListResponse> => {
  const response = await api.get<CropPlanListResponse>('/api/crop-plan', {
    params: { active_only: activeOnly },
  });
  return response.data;
};

export const fetchCropPlan = async (planId: number): Promise<CropPlanResponse> => {
  const response = await api.get<CropPlanResponse>(`/api/crop-plan/${planId}`);
  return response.data;
};

export const updateCropPlan = async (planId: number, data: CropPlanUpdate): Promise<CropPlanResponse> => {
  const response = await api.patch<CropPlanResponse>(`/api/crop-plan/${planId}`, data);
  return response.data;
};

export const deleteCropPlan = async (planId: number): Promise<void> => {
  await api.delete(`/api/crop-plan/${planId}`);
};

export const deleteCropPlans = async (): Promise<{ success: boolean; message: string }> => {
  const response = await api.delete('/api/data-ownership/delete', {
    data: { data_type: 'crop_plans' },
  });
  return response.data;
};
