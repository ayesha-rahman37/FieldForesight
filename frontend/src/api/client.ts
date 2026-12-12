import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? (import.meta.env.PROD ? 'https://fieldforesight.onrender.com' : 'http://localhost:8000'),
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
      const isAuthPage = window.location.pathname === '/login' || window.location.pathname === '/signup';
      if (!isAuthPage && window.location.pathname !== '/') {
        // Smoothly redirect to login with query param
        window.location.href = `/login?redirect=${encodeURIComponent(window.location.pathname)}`;
      }
    }
    return Promise.reject(error);
  }
);

export default api;
