// Vercel rewrites /api to Render, keeping session cookies first-party.
const isVercel = import.meta.env.PROD && window.location.hostname.endsWith('.vercel.app');
export const apiBaseUrl = isVercel
  ? ''
  : (import.meta.env.VITE_API_URL ?? (import.meta.env.PROD
      ? 'https://fieldforesight.onrender.com'
      : 'http://localhost:8000')).replace(/[/]+$/, '');
