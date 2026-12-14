import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { translateAuthError } from '../../utils/emailValidator';
import { formatApiDetail } from '../../api/apiError';

interface GoogleCredential { credential?: string; state?: string }
interface GoogleIdentity {
  initialize: (config: Record<string, unknown>) => void;
  renderButton: (container: HTMLElement, config: Record<string, unknown>) => void;
}
interface RealGoogleSignInButtonProps {
  onError?: (message: string) => void;
  onLink?: (credential: string) => Promise<void>;
}

const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID?.trim();
export const googleSignInAvailable = Boolean(clientId);
let googleScript: Promise<GoogleIdentity> | null = null;
let initialized = false;
let widgetNumber = 0;
const handlers = new Map<string, (response: GoogleCredential) => void>();

function loadGoogleIdentity(): Promise<GoogleIdentity> {
  const identity = () => (window as Window & { google?: { accounts?: { id?: GoogleIdentity } } }).google?.accounts?.id;
  const existing = identity();
  if (existing) return Promise.resolve(existing);
  if (!googleScript) {
    googleScript = new Promise<GoogleIdentity>((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      const fail = () => {
        clearTimeout(timer);
        script.remove();
        googleScript = null;
        reject(new Error('Google Identity Services did not load'));
      };
      const timer = window.setTimeout(fail, 10000);
      script.onload = () => {
        const api = identity();
        if (!api) return fail();
        clearTimeout(timer);
        resolve(api);
      };
      script.onerror = fail;
      document.head.append(script);
    });
  }
  return googleScript;
}

export function RealGoogleSignInButton({ onError, onLink }: RealGoogleSignInButtonProps) {
  const { loginWithGoogle } = useAuth();
  const { language, t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();
  const container = useRef<HTMLDivElement>(null);
  const inFlight = useRef(false);
  const latest = useRef({ loginWithGoogle, onError, onLink, navigate, location, language });
  const [enabled, setEnabled] = useState(false);
  const [state, setState] = useState<'idle' | 'loading' | 'ready' | 'unavailable'>('idle');
  const [verifying, setVerifying] = useState(false);
  useEffect(() => {
    latest.current = { loginWithGoogle, onError, onLink, navigate, location, language };
  }, [loginWithGoogle, onError, onLink, navigate, location, language]);

  const receiveCredential = useCallback(async ({ credential }: GoogleCredential) => {
    const options = latest.current;
    const isBangla = options.language === 'bn';
    if (inFlight.current) return;
    if (!credential) {
      options.onError?.(isBangla ? 'গুগল সাইন-ইন সম্পন্ন হয়নি।' : 'Google authentication failed.');
      return;
    }
    inFlight.current = true;
    setVerifying(true);
    try {
      if (options.onLink) {
        await options.onLink(credential);
        return;
      }
      await options.loginWithGoogle(credential);
      const target = new URLSearchParams(options.location.search).get('redirect') || '/dashboard';
      options.navigate(
        target.startsWith('/') && !target.startsWith('//') && !target.includes('\\') ? target : '/dashboard'
      );
    } catch (error: unknown) {
      const response = error as { response?: { data?: { detail?: unknown } }; message?: string };
      const detail = formatApiDetail(response?.response?.data?.detail) || response?.message || '';
      options.onError?.(translateAuthError(detail, options.language)
        || (isBangla ? 'গুগল সাইন-ইন সম্পন্ন হয়নি।' : 'Google authentication failed.'));
    } finally {
      inFlight.current = false;
      setVerifying(false);
    }
  }, []);

  useEffect(() => {
    if (!enabled || !clientId) return;
    let active = true;
    let observer: MutationObserver | undefined;
    let timer: number | undefined;
    const onFailure = () => {
      if (active) {
        setState('unavailable');
        setEnabled(false);
      }
    };
    const widgetState = `fieldforesight-${++widgetNumber}`;
    handlers.set(widgetState, receiveCredential);
    setState('loading');
    loadGoogleIdentity().then((google) => {
      const el = container.current;
      if (!active || !el) return;
      if (!initialized) {
        google.initialize({
          client_id: clientId,
          callback: (response: GoogleCredential) => {
            if (response.state) handlers.get(response.state)?.(response);
          },
          auto_select: false,
        });
        initialized = true;
      }
      el.replaceChildren();
      const observe = () => {
        if (active && el.querySelector('iframe')) {
          setState('ready');
          observer?.disconnect();
          clearTimeout(timer);
        }
      };
      observer = new MutationObserver(observe);
      observer.observe(el, { childList: true, subtree: true });
      timer = window.setTimeout(onFailure, 8000);
      google.renderButton(el, {
        type: 'standard', theme: 'outline', size: 'large', text: 'continue_with',
        width: Math.max(180, Math.min(el.parentElement?.clientWidth || 280, 400)),
        locale: language,
        state: widgetState,
      });
      observe();
    }).catch(onFailure);
    return () => {
      active = false;
      observer?.disconnect();
      clearTimeout(timer);
      handlers.delete(widgetState);
    };
  }, [enabled, language, receiveCredential]);

  if (!googleSignInAvailable) return null;

  return (
    <div className="w-full space-y-2">
      {!enabled && (
        <button
          type="button"
          onClick={() => setEnabled(true)}
          className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50"
        >
          {state === 'unavailable'
            ? t('গুগল সাইন-ইন আবার চেষ্টা করুন', 'Retry Google sign-in')
            : t('গুগল সাইন-ইন খুলুন', 'Open Google sign-in')}
        </button>
      )}
      {state === 'unavailable' && <p role="alert" className="text-sm text-slate-600">
        {t('এখন গুগল সাইন-ইন লোড করা যায়নি। চাইলে FieldForesight পাসওয়ার্ড দিয়ে সাইন ইন করুন।',
          'Google sign-in could not load. You can still sign in with your FieldForesight password.')}
      </p>}
      {(state === 'loading' || verifying) && <p role="status" className="text-sm text-slate-600">
        {verifying
          ? t('গুগল অ্যাকাউন্ট যাচাই করা হচ্ছে…', 'Verifying Google account…')
          : t('গুগল সাইন-ইন লোড হচ্ছে…', 'Loading Google sign-in…')}
      </p>}
      <div ref={container} hidden={!enabled || verifying} className="w-full min-h-[44px]" />
    </div>
  );
}
