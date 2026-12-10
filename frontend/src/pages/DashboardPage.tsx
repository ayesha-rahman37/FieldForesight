import React, { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { ProtectedRoute } from '../components/common/ProtectedRoute';
import { useLanguage } from '../context/LanguageContext';
import { useChat } from '../context/ChatContext';
import { MyDataPanel } from '../features/personalization/MyDataPanel';
import { UserProfile } from '../features/personalization/UserProfile';
import { AdminPanel } from '../features/admin/AdminPanel';
import { LiveAgriNewsTicker } from '../features/forecast/LiveAgriNewsTicker';

interface DashboardPageProps {
  initialCrop?: string;
  initialRegion?: string;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ initialCrop = '', initialRegion = '' }) => {
  const { t } = useLanguage();
  const { search } = useLocation();
  const { setPageContext } = useChat();
  const tab = new URLSearchParams(search).get('tab');
  const selection = new URLSearchParams();
  if (initialCrop) selection.set('crop', initialCrop);
  if (initialRegion) selection.set('region', initialRegion);
  const insights = '/yield-insights' + (selection.size ? '?' + selection.toString() : '');

  useEffect(() => {
    // Do not surface or pass the retired dashboard estimate to chat.
    try { localStorage.removeItem('fieldforesight_active_forecast'); } catch { /* Storage may be unavailable. */ }
    setPageContext({ crop: initialCrop || undefined, region: initialRegion || undefined, predicted_yield: null });
  }, [initialCrop, initialRegion, setPageContext]);

  return (
    <div className="min-h-screen text-slate-900 bg-[#F4F6F8]">
      <main className="max-w-[1400px] mx-auto px-4 sm:px-6 py-5 space-y-5">
        {tab === 'my-data' ? <ProtectedRoute><MyDataPanel /></ProtectedRoute>
          : tab === 'profile' ? <ProtectedRoute><UserProfile /></ProtectedRoute>
          : tab === 'admin' ? <ProtectedRoute requiredRole="admin"><AdminPanel /></ProtectedRoute>
          : <>
            <ErrorBoundary featureName={t('কৃষি সংবাদ', 'Agri News')}>
              <LiveAgriNewsTicker selectedDistrict={initialRegion} />
            </ErrorBoundary>
            <section className="bg-white border border-slate-200 rounded-2xl p-6 sm:p-10">
              <h1 className="text-2xl font-bold mb-2">{t('ফলন ও খামারের পরিকল্পনা', 'Yield & Farm Planning')}</h1>
              <p className="text-sm text-slate-600 max-w-2xl">{t('নতুন ডেটাসেটের মৌসুমি অনুমান দেখতে ফসল, জেলা ও মৌসুম বেছে নিন। পুরোনো পূর্বাভাস ও আবহাওয়া সিমুলেশন আর চালু নেই।', 'Choose a crop, district and season to see estimates from the current dataset. The previous forecast and its weather simulation have been retired.')}</p>
              <div className="mt-5 flex flex-wrap gap-3">
                <Link to={insights} className="rounded-xl bg-emerald-800 px-4 py-2.5 text-sm text-white font-semibold">{t('ফলন ইনসাইটস', 'Open Yield Insights')}</Link>
                <Link to="/market-profit" className="rounded-xl border border-emerald-900/20 px-4 py-2.5 text-sm font-semibold text-emerald-900">{t('বাজার ও লাভ', 'Market & Profit')}</Link>
                <Link to="/farm-plans" className="rounded-xl border border-emerald-900/20 px-4 py-2.5 text-sm font-semibold text-emerald-900">{t('খামারের পরিকল্পনা', 'Farm Plan')}</Link>
              </div>
            </section>
          </>}
      </main>
    </div>
  );
};

export default DashboardPage;
