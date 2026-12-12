import axios from 'axios';
import { apiBaseUrl } from './baseUrl';

const publicPaths = new Set(['', 'login', 'signup', 'docs', 'security']);

const api = axios.create({
  baseURL: apiBaseUrl,
  // Session travels in the httpOnly cookie; JS never touches the token.
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  const lang = localStorage.getItem('fieldforesight_lang') || 'en';
  config.headers['Accept-Language'] = lang;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401) {
      localStorage.removeItem('fieldforesight_active_forecast');
      const path = window.location.pathname.split('/').filter(Boolean).join('/');
      const isSessionProbe = error.config?.url?.endsWith('/api/auth/me');
      if (!publicPaths.has(path) && !isSessionProbe) {
        // Smoothly redirect to login with query param
        window.location.href = `/login?redirect=${encodeURIComponent(window.location.pathname)}`;
      }
    }
    return Promise.reject(error);
  }
);

export default api;
