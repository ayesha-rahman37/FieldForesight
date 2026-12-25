import { useMemo } from 'react';
import { DocsEditor } from '../features/admin/DocsEditor';
import { PublicDocs } from '../features/admin/PublicDocs';
import { defaultContent } from '../features/admin/docsModule';
import { useLanguage } from '../context/LanguageContext';


export function DocsPage({ admin = false }: { admin?: boolean }) {
  const { t } = useLanguage();
  const initial = useMemo(() => defaultContent([
    {
      id: 'walkthrough', title: t('বিচারকদের জন্য ডেমো', 'Judge walkthrough'),
      body: t('সাইন ইন করে Dashboard অথবা Yield Insights-এ Rice → Rangpur → Boro বাছুন। একই ফসল, জেলা ও মৌসুমের ফলন অনুমান মিলিয়ে দেখুন। Market & Profit-এ নিজের ক্রেতার দাম, জমি ও খরচ দিয়ে আনুমানিক লাভ বা লোকসান দেখুন। উদাহরণের দাম ও খরচ বাস্তব দর হিসেবে ব্যবহার করবেন না।', 'Sign in, select Rice → Rangpur → Boro in Dashboard or Yield Insights, and compare the same seasonal estimate. Follow the estimate into Market & Profit, enter your own buyer quote, land area and costs, and review the estimated profit or loss. Mark any example quote and costs as illustrative.'),
    },
    {
      id: 'architecture', title: t('সিস্টেম ও AI কীভাবে কাজ করে', 'System and AI architecture'),
      body: t('React ওয়েব অ্যাপ ফসল, জেলা ও মৌসুম FastAPI ব্যাকএন্ডে পাঠায়। Dashboard ও Yield Insights একই যাচাইকৃত মৌসুমি ফলন পদ্ধতি ব্যবহার করে। অতীতের পর্যবেক্ষণ ও নতুন অনুমান আলাদা। Open-Meteo আবহাওয়ার তথ্য দেয়; 7Timer বিকল্প উৎস। কৃষি সহকারী Groq-তে হোস্ট করা AI ব্যবহার করে। সব প্রশ্নের উত্তর যাচাই করা তথ্য হিসেবে ধরবেন না।', 'The React app sends crop, district and season to FastAPI. Dashboard and Yield Insights use the same validated seasonal estimate. Historical observations and forecast estimates are labeled separately. District weather is sourced from Open-Meteo with 7Timer as a fallback. The agricultural assistant uses a Groq-hosted model; its answers are not automatically verified facts.'),
    },
    {
      id: 'evidence', title: t('ডেটা, মডেল যাচাই ও সীমাবদ্ধতা', 'Data, validation and limitations'),
      body: t('Seasonal Yield রিপোর্টে ২০১৩–২০২২ প্রশিক্ষণ ও ২০২৩–২০২৫ পরীক্ষা আলাদা। Last-observed baseline-এর MAE ০.৫৪৮ এবং boosted model-এর ০.৫৫২ টন/হেক্টর। তাই baseline দেখানো হয়, boosted estimate পাশে থাকে। এগুলো মাঠে ফলন বাড়ার প্রমাণ নয়। যাচাইকৃত মৌসুমি মডেলে আবহাওয়ার পরিবর্তনের সরাসরি প্রভাব শেখানো হয়নি। সিমুলেশন পরিকল্পনার শর্ত, যাচাইকৃত ভবিষ্যদ্বাণী নয়।', 'The Seasonal Yield report uses 2013–2022 for training and 2023–2025 for evaluation. Last-observed baseline MAE is 0.548 versus 0.552 t/ha for the boosted model, so baseline is shown alongside the trained estimate. These figures do not measure on-farm improvement. The validated seasonal model does not learn direct weather sensitivity. Scenario planning uses explicitly stated hypothetical assumptions, not a validated weather-to-yield prediction.'),
    },
    {
      id: 'governance', title: t('উৎস, গোপনীয়তা ও নিরাপদ ব্যবহার', 'Sources, privacy and safe use'),
      body: t('BAMIS ও DAE কৃষি আপডেট, Open-Meteo ও 7Timer আবহাওয়া এবং সরকারি বাজারদরের উৎস ও প্রকাশনার তারিখ অ্যাপে চিহ্নিত। পুরোনো সরকারি বাজারদরকে আজকের দর ধরা যাবে না। লাভের জন্য নিজের ক্রেতার দাম দিন। ব্যক্তিগত Farm Plan দেখতে সাইন ইন লাগে। কৃষি পরামর্শে বাস্তব প্রয়োগের আগে স্থানীয় কৃষি কর্মকর্তার সঙ্গে মিলিয়ে নিন।', 'The app labels BAMIS and DAE updates, Open-Meteo and 7Timer forecasts, and dated government market references; unavailable sources are identified rather than invented. Published market references may be old and are not your farmgate quote. Use your own quote for profit calculations. Private farm plans require sign-in. Consult local agricultural staff before acting on high-risk advice.'),
    },
  ]), [t]);
  return admin ? <DocsEditor initial={initial} /> : <PublicDocs initial={initial} />;
}
