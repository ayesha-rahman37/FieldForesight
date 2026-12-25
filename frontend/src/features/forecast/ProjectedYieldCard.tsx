import React from 'react';
import { useLanguage } from '../../context/LanguageContext';

interface ProjectedYieldCardProps {
  predictedYield: number;
  region: string;
  method: string;
}

export const ProjectedYieldCard: React.FC<ProjectedYieldCardProps> = ({
  predictedYield,
  region,
  method,
}) => {
  const { t } = useLanguage();
  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-xs" aria-label={t('পূর্বাভাসকৃত ফলন', 'Projected yield')}>
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h3 className="text-[11px] font-bold uppercase tracking-[0.06em] text-slate-600">
          {t(`পূর্বাভাসকৃত ফলন · ${region} জেলা`, `PROJECTED YIELD · ${region.toUpperCase()} DISTRICT`)}
        </h3>
        <span className="px-2.5 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-bold uppercase tracking-wider">
          {method}
        </span>
      </div>
      <div className="mt-3 flex items-baseline gap-2.5 flex-wrap">
        <span className="text-5xl sm:text-[52px] font-black text-slate-900 leading-none tracking-tight">
          {predictedYield.toFixed(2)}
        </span>
        <span className="text-lg font-bold text-slate-500">t/ha</span>
      </div>
      <p className="text-xs text-slate-500 mt-2.5 leading-relaxed">
        {t('নির্বাচিত ফসল, জেলা ও মৌসুমের আনুমানিক ফলন।', 'Estimated seasonal yield for the selected crop and district.')}
      </p>
      <div className="mt-6 pt-2 border-t border-slate-100 flex items-center justify-between gap-2 text-xs">
        <span className="font-bold text-slate-700">{t('পূর্বাভাসের পরিসর ক্যালিব্রেট করা হয়নি', 'Forecast range not calibrated')}</span>
        <span className="text-slate-500">{t('একক অনুমান:', 'Point estimate:')} <strong className="font-bold text-slate-900">{predictedYield.toFixed(2)} t/ha</strong></span>
      </div>
    </div>
  );
};
