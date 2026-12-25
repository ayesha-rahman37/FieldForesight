import { apiBaseUrl } from '../api/baseUrl';
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useLanguage } from '../context/LanguageContext'

const base = apiBaseUrl;
const bam = 'https://www.bamis.gov.bd'
const dam = 'https://market.dam.gov.bd/market_daily_price_report/damweb/PublicPortal/index.php'
const dae = 'https://dae.gov.bd/pages/news'
const dateFormat = (language: string) => new Intl.DateTimeFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { dateStyle: 'long', timeZone: 'Asia/Dhaka' })
const checkedFormat = (language: string) => new Intl.DateTimeFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Dhaka' })
const moneyFormat = (language: string) => new Intl.NumberFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { maximumFractionDigits: 2 })
type Feed<T> = { items: T[]; checked_ok: boolean; last_success: string | null; source: string }
type Notice = { title: string; date: string; url: string; kind: 'national' | 'special' | 'news'; recent_days: number; valid_from?: string; valid_until?: string }
type Quote = { crop: string; product: string; product_bn: string; tier: 'wholesale' | 'retail'; district: string; market?: string; market_bn?: string; source?: string; date: string; min: number; max: number; unit: string; url: string }
type News = { national: Feed<Notice>; special: Feed<Notice>; dae_news: Feed<Notice>; district_url: string }
type Prices = Feed<Quote> & { market_directory: string; sources?: Array<Omit<Feed<Quote>, 'items'> & {name: string}> }
const panel = 'rounded-3xl border border-emerald-200 p-5 text-slate-900 shadow-sm sm:p-6'
const subtle = 'text-sm text-slate-600'
const link = 'font-semibold text-emerald-800 underline underline-offset-4 hover:text-emerald-950'

function useSource<T>(path: string) {
  const [data, setData] = useState<T | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [version, setVersion] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      try {
        const response = await fetch(base + '/api/public-updates/' + path, { signal: controller.signal, cache: 'no-store' })
        if (!response.ok) throw new Error('Source request failed')
        const next: T = await response.json()
        if (!controller.signal.aborted) { setData(next); setState('ready') }
      } catch {
        if (!controller.signal.aborted) setState('failed')
      }
    }
    void load()
    const timer = window.setInterval(() => { if (!document.hidden) void load() }, 30 * 60 * 1000)
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [path, version])
  return { data, state, refresh: () => { setState('loading'); setVersion(n => n + 1) } }
}

function age(date: string) {
  const today = new Date(Date.now() + 6 * 3600000).toISOString().slice(0, 10)
  return Math.floor((Date.parse(today) - Date.parse(date)) / 86400000)
}
function englishNotice(row: Notice) {
  if (row.kind === 'national') return 'National agrometeorological advisory (Bangla bulletin)';
  if (row.kind === 'news') return 'Department of Agricultural Extension news (Bangla original)';
  if (/বন্যা/.test(row.title)) return 'Flood-related agriculture bulletin (Bangla original)';
  if (/ঘূর্ণিঝড়|ঘূর্ণিঝড়/.test(row.title)) return 'Cyclone-related agriculture bulletin (Bangla original)';
  if (/বৃষ্টি/.test(row.title)) return 'Rainfall-related agriculture bulletin (Bangla original)';
  return 'Special agrometeorological bulletin (Bangla original)';
}

function DateText({ value }: { value: string }) {
  const { language } = useLanguage()
  return <time dateTime={value}>{dateFormat(language).format(new Date(value))}</time>
}
function NoticeEntry({ row }: { row: Notice }) {
  const { t, language } = useLanguage()
  return <li className="space-y-1 py-3">
    <a className={link} href={row.url} target="_blank" rel="noreferrer">{language === 'bn' ? row.title : englishNotice(row)}</a>
    {language !== 'bn' && row.kind !== 'national' && <p className={subtle} lang="bn">{row.title}</p>}
    <p className={subtle}>{t('প্রকাশিত: ', 'Published: ')}<DateText value={row.date} /> · {age(row.date) > row.recent_days ? t('আর্কাইভ', 'Archived publication') : t('সাম্প্রতিক প্রকাশনা', 'Recent publication')} · {row.kind === 'news' ? 'DAE' : 'BAMIS'}</p>
    {row.valid_from && row.valid_until && <p className={subtle}>{t('বুলেটিনের উল্লেখিত সময়কাল: ', 'Bulletin period: ')}<DateText value={row.valid_from} /> – <DateText value={row.valid_until} />{age(row.valid_until) > 0 && <> · {t('মেয়াদ শেষ', 'Period ended')}</>}</p>}
  </li>
}
function UpdateNote<T>({ feed }: { feed: Feed<T> }) {
  const { t, language } = useLanguage()
  return <p className={subtle}>
    {feed.checked_ok ? t('সরকারি উৎস পরীক্ষা করা হয়েছে।', 'Official source checked.') : t('এখন উৎস যাচাই করা যাচ্ছে না। থাকলে শেষ যাচাই করা তথ্য দেখানো হচ্ছে।', 'The source could not be checked. The last verified results are shown if available.')}
    {feed.last_success && <>{t(' সর্বশেষ সফল যাচাই: ', ' Last successful check: ')}<time dateTime={feed.last_success}>{checkedFormat(language).format(new Date(feed.last_success))}</time>।</>}
  </p>
}
function Retry({ run, loading }: { run: () => void; loading: boolean }) {
  const { t } = useLanguage()
  return <button onClick={run} disabled={loading} className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-900 disabled:opacity-50">{loading ? t('যাচাই হচ্ছে…', 'Checking…') : t('আবার যাচাই', 'Check again')}</button>
}

export default function AgriUpdatesPage() {
  const { t, language } = useLanguage()
  const money = moneyFormat(language)
  const { data, state, refresh } = useSource<News>('news')
  const feeds = data ? [{ type: t('জাতীয় কৃষি আবহাওয়া', 'National agrometeorological advice'), feed: data.national }, { type: t('বিশেষ কৃষি আবহাওয়া বিজ্ঞপ্তি', 'Special agriculture weather bulletins'), feed: data.special }, { type: t('কৃষি সম্প্রসারণ অধিদপ্তরের খবর', 'Department of Agricultural Extension news'), feed: data.dae_news }] : []
  return <div className="min-h-screen w-full" style={{ backgroundColor: '#F4F6F8' }}><main className="mx-auto w-full max-w-[1400px] space-y-5 px-4 py-5 sm:px-6" lang={language}>
    <header className={panel + " bg-emerald-50/90"}>
      <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs font-bold tracking-[.15em] text-emerald-800">FieldForesight / {t('কৃষির খবর', 'Agri Updates')}</p><h1 className="text-3xl font-bold">{t('কৃষির খবর ও সতর্কতা', 'Agriculture News & Alerts')}</h1></div><Retry run={refresh} loading={state === 'loading'} /></div>
      <p className="mt-3 text-slate-600">{t('সরকারি কৃষি আবহাওয়া বুলেটিন, জেলা পরামর্শ ও কৃষি খবরের উৎস। পুরোনো বিজ্ঞপ্তি আর্কাইভ হিসেবে দেখানো হয়। প্রকাশের তারিখ মানেই সতর্কতা এখন কার্যকর নয়; বুলেটিনের সময়কাল ও স্থানীয় সরকারি পরামর্শ দেখুন।', 'Official agriculture weather bulletins, district advice, and news sources. Older reports are labeled as archived. Publication dates do not prove a warning is active; check the bulletin period and official local advice.')}</p>
    </header>
    {state === 'failed' && <p role="status" className={panel + " bg-white"}>{t('সাইটটি আপডেট আনতে পারেনি। নিচের সরকারি লিংকগুলো থেকে সরাসরি দেখুন।', 'Updates could not be loaded. Open the official sources below.')}</p>}
    {state === 'loading' && !data && <p role="status" className={panel + " bg-white"}>{t('সরকারি বুলেটিন যাচাই করা হচ্ছে…', 'Checking official bulletins…')}</p>}
    <div className="grid gap-4 sm:grid-cols-2">{feeds.filter(({feed}) => feed).map(({ type, feed }) => <section key={type} className={panel + " bg-white h-full"}>
      <h2 className="mb-2 text-xl font-semibold">{type}</h2><UpdateNote feed={feed} />
      {!feed.items.length && <p className="mt-4 text-slate-600">{t('যাচাই করা বুলেটিন পাওয়া যায়নি।', 'No verified bulletins are available.')}</p>}
      <ul className="mt-4 divide-y divide-emerald-100">{feed.items.slice(0, 2).map(row => <NoticeEntry key={row.url} row={row} />)}</ul>
      {feed.items.length > 2 && <details className="mt-2 rounded-xl border border-emerald-100 bg-emerald-50/60 px-3 py-2">
        <summary className="cursor-pointer font-semibold text-emerald-900">{t('আগের প্রকাশনা', 'Earlier publications')} ({money.format(feed.items.length - 2)})</summary>
        <ul className="mt-2 divide-y divide-emerald-100">{feed.items.slice(2).map(row => <NoticeEntry key={row.url} row={row} />)}</ul>
      </details>}
      <a className={link} href={feed.source} target="_blank" rel="noreferrer">{t('সরকারি উৎস খুলুন', 'Open official source')}</a>
    </section>)}</div>
    <section className={panel + " bg-white"}>
      <h2 className="mb-3 text-xl font-semibold">{t('আরও সরকারি আপডেট', 'More official updates')}</h2>
      <ul className="space-y-3"><li><a className={link} href={data?.district_url || bam + '/bulletin/district'} target="_blank" rel="noreferrer">{t('জেলা কৃষি আবহাওয়া বুলেটিন · BAMIS', 'District agriculture weather bulletins · BAMIS')}</a></li>
        <li><a className={link} href={dae} target="_blank" rel="noreferrer">{t('কৃষি সম্প্রসারণ অধিদপ্তর · সংবাদ ও নোটিশ', 'Department of Agricultural Extension · News and notices')}</a></li>
        <li><Link className={link} to="/market-profit">{t('বাজারদর ও লাভের হিসাব', 'Market Prices & Profit')}</Link></li></ul>
    </section>
  </main></div>
}

export function CurrentMarketFeed({ crop, district = '' }: { crop: string; district?: string }) {
  const { t, language } = useLanguage()
  const money = moneyFormat(language)
  const { data, state, refresh } = useSource<Prices>('prices')
  const cropKey = crop.trim().toLowerCase()
  const districtKey = district.trim().toLowerCase()
  const matched = data?.items.filter(row => !cropKey || row.crop.toLowerCase() === cropKey || (cropKey === 'paddy' && row.crop === 'Rice')) ?? []
  const local = matched.filter(row => row.district.toLowerCase() === districtKey && age(row.date) <= 7)
  const quotes = districtKey && local.length ? matched.filter(row => row.district.toLowerCase() === districtKey) : matched
  const sources = data?.sources ?? []
  return <section className={panel + " bg-white"} lang={language}>
    <div className="flex flex-wrap items-start justify-between gap-3"><h2 className="text-xl font-semibold">{t('সরকারি বাজারদর আপডেট', 'Government Market Price Updates')}</h2><Retry run={refresh} loading={state === 'loading'} /></div>
    <p className="my-2 text-sm text-slate-600">{t('প্রকাশিত তারিখ ও বাজারের ধরন দেখুন। চাল/আটার দাম ধান/গমের খামারদর নয়। এখানে দেখানো দর লাভের হিসাবে বসানো হয় না।', 'Check the report date and market tier. Milled rice and atta prices are not farm-gate paddy or wheat prices. These quotes do not fill the profit calculator.')}</p>
    {data && !sources.length && <UpdateNote feed={data} />}
    {sources.map(source => <div className={subtle} key={source.name}>
      <a className={link} href={source.source} target="_blank" rel="noreferrer">{source.name}</a>: {source.checked_ok ? t('উৎস যাচাই হয়েছে', 'Source checked') : t('এখন উৎস যাচাই করা যায়নি; তারিখসহ শেষ যাচাই করা তথ্য থাকলে দেখানো হচ্ছে', 'Source unavailable; dated last verified data shown when available')}.
      {source.last_success && <>{t(' সর্বশেষ সফল যাচাই: ', ' Last successful check: ')}<time dateTime={source.last_success}>{checkedFormat(language).format(new Date(source.last_success))}</time>.</>}
    </div>)}
    {!!districtKey && state === 'ready' && !local.length && <p className="mt-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{t('নির্বাচিত জেলার সাম্প্রতিক যাচাই করা দর নেই। অন্য এলাকার দর কেবল তুলনার জন্য।', 'No recent verified quote for the selected district. Other markets are for context only.')}</p>}
    {state === 'failed' && <p role="status" className={subtle}>{t('স্বয়ংক্রিয় উৎস এখন যাচাই করা যাচ্ছে না। নিচে সরকারি পোর্টাল খুলুন।', 'The automatic source is unavailable. Open the official portal below.')}</p>}
    {state === 'ready' && !quotes.length && <p className="mt-3 text-slate-600">{t('এই ফসলের জন্য স্বয়ংক্রিয় উৎসে যাচাই করা দর পাওয়া যায়নি। নিচের রেফারেন্স বা সরকারি পোর্টাল দেখুন।', 'No verified automatic quote is available for this crop. See the dated references or the official portal below.')}</p>}
    <ul className="my-3 grid gap-2 sm:grid-cols-2">{quotes.map(row => <li key={row.product + row.tier + row.district + row.source} className="rounded-xl border border-emerald-100 bg-emerald-50 px-4 py-3">
      <p className="font-semibold">{language === 'bn' ? row.product_bn : row.product} · {language === 'bn' ? (row.market_bn || row.district) : (row.market || row.district)} · {row.tier === 'wholesale' ? t('পাইকারি', 'Wholesale') : t('খুচরা', 'Retail')}</p>
      <p className="text-lg font-semibold text-emerald-900">৳{money.format(row.min)}{row.min === row.max ? '' : '–' + money.format(row.max)} / {t('কেজি', 'kg')}</p>
      <p className={subtle}><DateText value={row.date} /> · {age(row.date) > 7 ? t('৭ দিনের বেশি পুরোনো; বর্তমান দর নয়', 'Over 7 days old; not a current price') : t('সাম্প্রতিক প্রকাশিত দর', 'Recently published quote')} · <a className={link} href={row.url} target="_blank" rel="noreferrer">{row.source || t('খাদ্য মন্ত্রণালয়', 'Ministry of Food')}</a></p>
    </li>)}</ul>
    <a className={link} href={data?.market_directory || dam} target="_blank" rel="noreferrer">{t('কৃষি বিপণন অধিদপ্তরের দৈনিক বাজারদর খুলুন', 'Open the Department of Agricultural Marketing daily prices')}</a>
  </section>
}
