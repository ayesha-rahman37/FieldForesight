import api from './client';
import type { User } from '../features/personalization/types';

// Render can take time to wake; never leave an auth form waiting indefinitely.
const authRequest = { timeout: 60_000 };

export interface LoginResponse {
  token_type: string;
}

export interface CropItem {
  id: number;
  name: string;
  type?: string;
}

export interface RegionItem {
  id: number;
  name: string;
}

export interface RegisterPayload {
  username: string;
  email: string;
  password: string;
  region?: string;
}

export const registerUser = async (payload: RegisterPayload): Promise<LoginResponse> => {
  const response = await api.post<LoginResponse>('/api/auth/register', payload, authRequest);
  return response.data;
};

export const loginUser = async (username: string, password: string): Promise<LoginResponse> => {
  const response = await api.post<LoginResponse>('/api/auth/login', { username, password }, authRequest);
  return response.data;
};

export const googleOAuthLogin = async (credential: string): Promise<LoginResponse> => {
  const response = await api.post<LoginResponse>('/api/auth/oauth/google', { credential }, authRequest);
  return response.data;
};

export const linkGoogleAccount = async (credential: string, password: string): Promise<void> => {
  await api.post('/api/auth/oauth/google/link', { credential, password }, authRequest);
};

export const getMe = async (): Promise<User> => {
  const response = await api.get<User>('/api/auth/me', authRequest);
  return response.data;
};

export const logoutUser = async (): Promise<void> => {
  try {
    await api.post('/api/auth/logout', undefined, authRequest);
  } catch (err) {
    // Ignore error if session is already invalid
  }
};

export const isForecastCrop = (crop: string): boolean => crop.trim().toLowerCase() !== 'jute';

export const fetchCrops = async (): Promise<string[]> => {
  const response = await api.get<any[]>('/api/crops');
  if (Array.isArray(response.data)) {
    return response.data.map((item) => (typeof item === 'object' ? item.name : String(item))).filter(isForecastCrop);
  }
  return [];
};

export const fetchRegions = async (): Promise<string[]> => {
  const response = await api.get<any[]>('/api/regions');
  if (Array.isArray(response.data)) {
    return response.data.map((item) => (typeof item === 'object' ? item.name : String(item)));
  }
  return [];
};
