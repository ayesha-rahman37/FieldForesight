import { Link } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';

const repo = 'https://github.com/ayesha-rahman37/FieldForesight';
const localApi = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

export function DocsPage() {
  const { t } = useLanguage();
  const sections = [
    {
      id: 'walkthrough', title: t('বিচারকদের জন্য ডেমো', 'Judge walkthrough'),
      body: t('সাইন ইন করে Yield Insights-এ Rice → Rangpur → Boro বাছুন। মৌসুমি অনুমান থেকে Market & Profit-এ যান, নিজের নমুনা ক্রেতার দাম, জমি ও খরচ দিন এবং ফল My Farm Plan-এ সেভ করুন। আবহাওয়া দেখতে Dashboard ব্যবহার করুন।', 'Sign in, then select Rice → Rangpur → Boro in Yield Insights. Follow the seasonal estimate into Market & Profit, enter a sample buyer quote, land area and costs, and save the result to My Farm Plan. Use Dashboard for district weather.'),
    },
    {
      id: 'architecture', title: t('সিস্টেম ও AI কীভাবে কাজ করে', 'System and AI architecture'),
      body: t('React ওয়েব অ্যাপ ফসল, জেলা ও মৌসুম FastAPI ব্যাকএন্ডে পাঠায়। Seasonal Yield-এর আগে তৈরি করা অনুমান, Dashboard-এর আলাদা v3 মডেল এবং Open-Meteo আবহাওয়া আলাদা উৎস। কৃষি সহকারী Groq-তে হোস্ট করা AI ব্যবহার করে। সব প্রশ্নের উত্তর যাচাই করা তথ্য হিসেবে ধরবেন না।', 'The React app sends crop, district and season to FastAPI. The precomputed Seasonal Yield estimates, the separate Dashboard v3 model and Open-Meteo weather are distinct inputs. The agricultural assistant uses a Groq-hosted model; its answers are not automatically verified facts.'),
    },
    {
      id: 'evidence', title: t('ডেটা, মডেল যাচাই ও সীমাবদ্ধতা', 'Data, validation and limitations'),
      body: t('Seasonal Yield রিপোর্টে ২০১৩–২০২২ প্রশিক্ষণ ও ২০২৩–২০২৫ পরীক্ষা আলাদা। Last-observed baseline-এর MAE ০.৫৪৮ এবং boosted model-এর ০.৫৫২ টন/হেক্টর। তাই baseline দেখানো হয়, boosted estimate পাশে থাকে। এগুলো মাঠে ফলন বাড়ার প্রমাণ নয়। Dashboard-এর আলাদা v3 মডেল না থাকলে সেটার ফল দেখানো হয় না।', 'The Seasonal Yield report uses 2013–2022 for training and 2023–2025 for evaluation. Last-observed baseline MAE is 0.548 versus 0.552 t/ha for the boosted model, so baseline is shown alongside the trained estimate. These figures do not measure on-farm improvement. The separate Dashboard v3 forecast is unavailable where its model is not installed.'),
    },
    {
      id: 'governance', title: t('উৎস, গোপনীয়তা ও নিরাপদ ব্যবহার', 'Sources, privacy and safe use'),
      body: t('BAMIS কৃষি বুলেটিন, Open-Meteo আবহাওয়া, আর সরকারি বাজারদরের উৎস অ্যাপে চিহ্নিত। পুরোনো সরকারি বাজারদরকে আজকের দর ধরা যাবে না। লাভের জন্য নিজের ক্রেতার দাম দিন। ব্যক্তিগত Farm Plan দেখতে সাইন ইন লাগে। কৃষি পরামর্শে বাস্তব প্রয়োগের আগে স্থানীয় কৃষি কর্মকর্তার সঙ্গে মিলিয়ে নিন।', 'The app labels BAMIS advisories, Open-Meteo forecasts and government market references. Published market references may be old and are not your farmgate quote. Use your own quote for profit calculations. Private farm plans require sign-in. Consult local agricultural staff before acting on high-risk advice.'),
    },
  ];
  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-8 sm:py-12">
      <header className="rounded-3xl bg-emerald-950 px-6 py-9 text-white sm:px-10">
        <p className="text-sm font-semibold text-emerald-200">FieldForesight · Code Catalysts</p>
        <h1 className="mt-2 text-3xl font-bold sm:text-4xl">{t('প্রজেক্ট ডকুমেন্টেশন', 'Project documentation')}</h1>
        <p className="mt-3 max-w-2xl text-emerald-100">{t('AgriSphere AI / YieldMax: ফলন অনুমান থেকে বাজারদর তুলনা ও খামার পরিকল্পনা। এই পেজ দেখতে লগইন লাগে না।', 'AgriSphere AI / YieldMax: from seasonal yield estimates to price comparison and farm plans. This page is readable without an account.')}</p>
      </header>
      <nav aria-label={t('ডকুমেন্টেশনের অংশ', 'Documentation sections')} className="flex flex-wrap gap-3 text-sm font-semibold text-emerald-800">
        {sections.map(({id, title}) => <a key={id} href={'#' + id} className="rounded-full border border-emerald-200 px-4 py-2 underline-offset-4 hover:underline">{title}</a>)}
      </nav>
      <div className="grid gap-4 md:grid-cols-2">
        {sections.map(({id, title, body}) => <section key={id} id={id} className="scroll-mt-24 rounded-2xl border border-emerald-100 bg-white p-5 sm:p-6">
          <h2 className="text-xl font-bold text-slate-900">{title}</h2>
          <p className="mt-3 leading-relaxed text-slate-700">{body}</p>
        </section>)}
      </div>
      <section className="rounded-2xl border border-emerald-100 bg-white p-6">
        <h2 className="text-xl font-bold">{t('সোর্স কোড ও API', 'Source code and API')}</h2>
        <p className="mt-2 text-slate-700">{t('সেটআপ ও চালানোর নির্দেশনা README-তে। Swagger শুধু লোকাল ডেভেলপমেন্টে থাকে।', 'Setup and run instructions are in the repository README. Interactive Swagger is available in local development only.')}</p>
        <div className="mt-4 flex flex-wrap gap-4 font-semibold text-emerald-800">
          <a className="underline" href={repo}>GitHub / README</a>
          <Link className="underline" to="/security">{t('নিরাপত্তা ও আর্কিটেকচার', 'Security and architecture')}</Link>
          {import.meta.env.DEV && <a className="underline" href={localApi + '/docs'}>{t('লোকাল Swagger API', 'Local Swagger API')}</a>}
        </div>
      </section>
    </main>
  );
}
