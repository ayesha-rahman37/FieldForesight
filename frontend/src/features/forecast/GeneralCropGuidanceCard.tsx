import { useLanguage } from '../../context/LanguageContext';

export interface GeneralCropGuidance {
  text_bn: string;
  text_en: string;
  source_name: string;
  source_url: string;
}

export function GeneralCropGuidanceCard({ guidance }: { guidance: GeneralCropGuidance }) {
  const { t } = useLanguage();

  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700">
      <p className="font-semibold text-slate-900">{t('ফসলের সাধারণ পরামর্শ', 'General crop guidance')}</p>
      <p className="mt-1 leading-relaxed">{t(guidance.text_bn, guidance.text_en)}</p>
      <p className="mt-1 text-[10px] text-slate-600">
        {t('এটি জমির বর্তমান অবস্থার সতর্কতা নয়। সূত্র: ', 'This is not a live field warning. Source: ')}
        <a className="underline" href={guidance.source_url} target="_blank" rel="noreferrer">
          {guidance.source_name}
        </a>
      </p>
    </div>
  );
}
