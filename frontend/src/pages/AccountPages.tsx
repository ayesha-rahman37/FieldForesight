import { PlanningPageHeader } from '../components/layout/PlanningPageHeader';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { linkGoogleAccount } from '../api/auth';
import { RealGoogleSignInButton, googleSignInAvailable } from '../components/auth/RealGoogleSignInButton';

const box = 'mx-auto my-6 max-w-3xl space-y-5 px-4 sm:px-6';
const field = 'mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-slate-900';
const button = 'rounded-xl bg-emerald-800 px-4 py-2.5 font-semibold text-white disabled:opacity-50';
const back = 'font-semibold text-emerald-800 underline underline-offset-4';

type Profile = { display_name: string; district: string; bio: string };
const blank: Profile = { display_name: '', district: '', bio: '' };

export function EditProfilePage() {
  const { t, language } = useLanguage();
  const { user, login: refreshUser } = useAuth();
  const [linkOpen, setLinkOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [googleError, setGoogleError] = useState('');
  const [linkSuccess, setLinkSuccess] = useState(false);
  const [profile, setProfile] = useState(blank);
  const [state, setState] = useState<'loading' | 'loadError' | 'ready' | 'saving' | 'saved' | 'error'>('loading');
  useEffect(() => {
    const cancel = new AbortController();
    api.get('/api/auth/profile', { signal: cancel.signal }).then(({ data }) => {
      if (!cancel.signal.aborted) { setProfile({ display_name: data.display_name || '', district: data.district || '', bio: data.bio || '' }); setState('ready'); }
    }).catch(() => { if (!cancel.signal.aborted) setState('loadError'); });
    return () => cancel.abort();
  }, []);
  const update = (key: keyof Profile, value: string) => { setProfile(p => ({ ...p, [key]: value })); if (state === 'saved') setState('ready'); };
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setState('saving');
    try { await api.put('/api/auth/profile', profile); setState('saved'); } catch { setState('error'); }
  };
  const linkGoogle = async (credential: string) => {
    if (!password) throw new Error('Enter your current FieldForesight password.');
    setGoogleError('');
    await linkGoogleAccount(credential, password);
    setPassword('');
    setLinkSuccess(true);
    setLinkOpen(false);
    await refreshUser();
  };
  return <main className={box} lang={language}>
    <PlanningPageHeader title={t('প্রোফাইল সম্পাদনা', 'Edit profile')} description={t('ঐচ্ছিক প্রোফাইল তথ্য এখান থেকে বদলান।', 'Update your optional profile information.')} />
    <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
    <dl className="space-y-2 rounded-xl bg-emerald-50 p-4 text-sm"><div><dt className="font-bold">{t('ইউজারনেম', 'Username')}</dt><dd>{user?.username}</dd></div><div><dt className="font-bold">{t('ইমেইল', 'Email')}</dt><dd>{user?.email}</dd></div></dl>
    <p className="text-sm text-slate-600">{t('এই অ্যাকাউন্টের ইউজারনেম, ইমেইল ও অন্য পরিচয় তথ্য এখানে বদলানো যাবে না। নিচের সব তথ্য ঐচ্ছিক।', 'Username, email and account identity are not editable here. All fields below are optional.')}</p>
    {state === 'loading' && <p role="status">{t('প্রোফাইল লোড হচ্ছে…', 'Loading your profile…')}</p>}
    {state === 'loadError' && <p role="alert">{t('প্রোফাইল লোড হয়নি। পেজটি আবার খুলুন।', 'Profile could not be loaded. Reopen this page to retry.')}</p>}
    {state !== 'loading' && state !== 'loadError' && <form onSubmit={submit} className="space-y-4">
      <label className="block">{t('যে নামে দেখাবে', 'Display name')}<input className={field} maxLength={80} value={profile.display_name} onChange={e => update('display_name',e.target.value)}/></label>
      <label className="block">{t('জেলা', 'District')}<input className={field} maxLength={80} value={profile.district} onChange={e => update('district',e.target.value)}/></label>
      <label className="block">{t('নিজের সম্পর্কে', 'About you')}<textarea className={field} maxLength={400} rows={3} value={profile.bio} onChange={e => update('bio',e.target.value)}/></label>
      <button className={button} disabled={state === 'saving'}>{t('সেভ করুন', 'Save profile')}</button>
      {state === 'saved' && <p role="status" className="text-emerald-900">{t('প্রোফাইল সেভ হয়েছে।', 'Profile saved.')}</p>}
      {state === 'error' && <p role="alert" className="text-red-700">{t('সেভ হয়নি। আবার চেষ্টা করুন।', 'Could not save. Try again.')}</p>}
    </form>}
    </div>
    {(googleSignInAvailable || user?.google_linked) && <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
      <h2 className="font-bold text-slate-900">{t('গুগল সাইন-ইন', 'Google sign-in')}</h2>
      {user?.google_linked || linkSuccess ? (
        <p role="status" className="text-sm text-emerald-900">{t('এই অ্যাকাউন্টের সঙ্গে গুগল যুক্ত আছে।', 'Google is linked to this account.')}</p>
      ) : <>
        <p className="text-sm text-slate-600">{t('একই যাচাইকৃত ইমেইলের গুগল অ্যাকাউন্ট যুক্ত করুন। FieldForesight শুধু সাইন-ইনের জন্য ইমেইল ও গুগল অ্যাকাউন্ট আইডি ব্যবহার করে; Gmail বা Drive-এর অনুমতি চায় না।', 'Link a Google account with the same verified email. FieldForesight uses only the email and Google account ID for sign-in; it does not request Gmail or Drive access.')}</p>
        {!linkOpen ? <button type="button" className={button} onClick={() => { setGoogleError(''); setLinkOpen(true); }}>
          {t('গুগল অ্যাকাউন্ট যুক্ত করুন', 'Link Google account')}
        </button> : <div className="space-y-3">
          <label className="block">{t('বর্তমান FieldForesight পাসওয়ার্ড', 'Current FieldForesight password')}
            <input className={field} type="password" autoComplete="current-password" maxLength={128} value={password} onChange={e => setPassword(e.target.value)} />
          </label>
          {password && <RealGoogleSignInButton onLink={linkGoogle} onError={setGoogleError} />}
          {googleError && <p role="alert" className="text-sm text-rose-700">{googleError}</p>}
          <button type="button" className={back} onClick={() => { setLinkOpen(false); setPassword(''); setGoogleError(''); }}>
            {t('বাতিল করুন', 'Cancel')}
          </button>
        </div>}
      </>}
    </section>}
    <Link className={back} to="/dashboard">{t('ড্যাশবোর্ডে ফিরুন', 'Back to dashboard')}</Link>
  </main>;
}
