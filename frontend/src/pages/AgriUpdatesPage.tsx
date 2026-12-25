import { apiBaseUrl } from '../api/baseUrl';
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useLanguage } from '../context/LanguageContext'
import { series } from '../features/marketReferenceData'
import { mergeMarketPrices, selectMarketPrices, type LiveMarketQuote, type MarketPrice } from '../features/marketPriceMerge'
import { localDate } from '../features/marketProfit'

const base = apiBaseUrl;
const bam = 'https://www.bamis.gov.bd'
const dam = 'https://market.dam.gov.bd/market_daily_price_report/damweb/PublicPortal/index.php'
const dae = 'https://dae.gov.bd/pages/news'
const dateFormat = (language: string) => new Intl.DateTimeFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { dateStyle: 'long', timeZone: 'Asia/Dhaka' })
const checkedFormat = (language: string) => new Intl.DateTimeFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Dhaka' })
const moneyFormat = (language: string) => new Intl.NumberFormat(language === 'bn' ? 'bn-BD' : 'en-GB', { maximumFractionDigits: 2 })
type Feed<T> = { items: T[]; checked_ok: boolean; last_success: string | null; source: string }
type Notice = { title: string; date: string; url: string; kind: 'national' | 'special' | 'news'; recent_days: number; valid_from?: string; valid_until?: string }
type News = { national: Feed<Notice>; special: Feed<Notice>; dae_news: Feed<Notice>; district_url: string }
type Prices = Feed<LiveMarketQuote> & { market_directory: string; sources?: Array<Omit<Feed<LiveMarketQuote>, 'items'> & {name: string}> }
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

function MarketQuoteRow({price}: {price: MarketPrice}) {
  const {t, language} = useLanguage()
  const money = moneyFormat(language)
  const row = price.latest
  const range = (low: number, high: number) => '৳' + money.format(low) + (high === low ? '' : '–' + money.format(high))
  const tier = row.tier === 'retail' ? t('খুচরা', 'Retail') : row.tier === 'wholesale' ? t('পাইকারি', 'Wholesale')
    : row.tier === 'farmgate' ? t('খামারদর', 'Farmgate') : t('ঐতিহাসিক ফসল কাটার সময়ের দর', 'Historical harvest-time price')
  const previous = price.previous
  const delta = previous ? ((row.low + row.high) / (previous.low + previous.high) - 1) * 100 : null
  return <li className="space-y-1.5 rounded-xl border border-slate-200 bg-white px-4 py-3">
    <p className="font-semibold">{language === 'bn' ? row.productBn : row.product}</p>
    <p className={subtle}>{language === 'bn' ? row.marketBn : row.market}{row.market.toLowerCase() !== row.district.toLowerCase() && <> · {t('জেলা: ', 'District: ')}{row.district}</>} · {tier} · {row.tier === 'harvest-time' ? t('অর্থবছর শেষ: ', 'FY ended: ') : ''}<DateText value={row.date} /></p>
    <p className="text-lg font-semibold text-emerald-900">{range(row.low, row.high)} / {t('কেজি', 'kg')}</p>
    <p className="text-xs">
      <span className={price.recent ? 'font-semibold text-emerald-800' : 'font-semibold text-amber-800'}>
        {row.tier === 'harvest-time' ? t('ঐতিহাসিক তুলনামূলক দর, বর্তমান নয়', 'Historical benchmark, not current')
          : price.recent ? t('সাম্প্রতিক প্রকাশিত দর', 'Recent published quote') : t('৭ দিনের বেশি পুরোনো; বর্তমান দর নয়', 'Over 7 days old; not a current price')}
      </span>
      {' · '}{row.origin === 'automatic' ? t('স্বয়ংক্রিয়ভাবে পাওয়া প্রতিবেদন', 'Automatic report') : t('সংরক্ষিত যাচাই করা প্রতিবেদন', 'Saved verified report')}
      {' · '}<a className={link} href={row.url} target="_blank" rel="noreferrer">{row.source}</a>
    </p>
    {price.conflict && <p className="text-xs font-semibold text-amber-900">{t('একই তারিখের আরেকটি উৎসে ভিন্ন দর আছে; নিশ্চিত হয়ে নিন।', 'Another source differs for this date; confirm the quote.')} {' '}
      <a className={link} href={price.conflict.url} target="_blank" rel="noreferrer">{price.conflict.source}</a></p>}
    {previous && row.tier !== 'harvest-time' && <details className="text-xs text-slate-600">
      <summary className="cursor-pointer font-semibold text-emerald-800">{t('আগের প্রকাশিত দর', 'Previous report')}</summary>
      <p className="mt-1">{range(previous.low, previous.high)} · <DateText value={previous.date} /> · {t('দর-সীমার মাঝামাঝি দামের পরিবর্তন', 'Range midpoint change')}: {delta! > 0 ? '+' : ''}{delta!.toFixed(1)}% · <a className={link} href={previous.url} target="_blank" rel="noreferrer">{previous.source}</a></p>
    </details>}
  </li>
}

export function CurrentMarketFeed({ crop, district = '' }: { crop: string; district?: string }) {
  const { t, language } = useLanguage()
  const { data, state, refresh } = useSource<Prices>('prices')
  const [showAll, setShowAll] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const prices = mergeMarketPrices(data?.items || [], series, localDate())
  const {visible, related, localRecent} = selectMarketPrices(prices, crop, district, showAll)
  const sources = data?.sources ?? []
  const displayed = expanded ? visible : visible.slice(0, 8)
  return <section className={panel + " bg-white"} lang={language} aria-labelledby="market-price-heading">
    <div className="flex flex-wrap items-start justify-between gap-3"><h2 id="market-price-heading" className="text-xl font-semibold">{t('সরকারি বাজারদর', 'Government Market Prices')}</h2><Retry run={refresh} loading={state === 'loading'} /></div>
    <p className="my-2 text-sm text-slate-600">{t('প্রতিটি পণ্য, বাজার ও দরের ধরন অনুযায়ী সর্বশেষ যাচাই করা প্রকাশিত দর। নতুন তথ্য না থাকলে তারিখসহ পুরোনো প্রতিবেদন দেখানো হয়। চাল/আটার দাম ধান/গমের খামারদর নয়; লাভের হিসাবের দর নিজে লিখুন।', 'Latest verified publication for each product, market and price tier. Dated saved reports are shown when newer data is unavailable. Milled rice and flour prices are not paddy or wheat farm-gate quotes; enter your own selling price below.')}</p>
    {data && <UpdateNote feed={data} />}
    {!!sources.length && <details className="my-2 text-xs text-slate-600">
      <summary className="cursor-pointer font-semibold text-emerald-800">{t('সরকারি উৎস যাচাইয়ের অবস্থা', 'Official source check status')}</summary>
      {sources.map(source => <p key={source.name} className="mt-1">
        <a className={link} href={source.source} target="_blank" rel="noreferrer">{source.name}</a>: {source.checked_ok ? t('উৎস যাচাই হয়েছে', 'Source checked') : t('এখন উৎস যাচাই করা যায়নি', 'Source unavailable')}.
        {source.last_success && <> {t('সর্বশেষ সফল যাচাই: ', 'Last successful check: ')}<time dateTime={source.last_success}>{checkedFormat(language).format(new Date(source.last_success))}</time>.</>}
      </p>)}
    </details>}
    {state === 'failed' && <p role="status" className="text-sm font-semibold text-amber-900">{t('স্বয়ংক্রিয় তথ্য এখন আনা যাচ্ছে না। তারিখসহ সংরক্ষিত তথ্য দেখানো হচ্ছে।', 'Automatic updates are unavailable; dated verified reports are shown instead.')}</p>}
    {state === 'loading' && !data && <p role="status" className={subtle}>{t('নতুন দর যাচাই হচ্ছে; সংরক্ষিত দর নিচে দেখুন।', 'Checking newer prices; saved reports are shown below.')}</p>}
    {!!district.trim() && !localRecent && <p className="my-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{t('নির্বাচিত জেলার সাম্প্রতিক যাচাই করা দর নেই; অন্য বাজারের দর শুধু তুলনার জন্য।', 'No recent verified quote for the selected district; prices from other markets are for context only.')}</p>}
    {!!crop.trim() && !related.length && <p className={subtle}>{t('এই ফসলের যাচাই করা দর পাওয়া যায়নি।', 'No verified quote for the selected crop.')}</p>}
    {!!crop.trim() && <button type="button" className="my-2 text-sm font-semibold text-emerald-800 underline" onClick={() => {setShowAll(value => !value); setExpanded(false)}}>{showAll ? t('নির্বাচিত ফসল দেখুন', 'Show selected crop') : t('অন্য ফসলের দর দেখুন', 'Show all crops')}</button>}
    <ul className="my-3 grid gap-2 sm:grid-cols-2">{displayed.map(price => <MarketQuoteRow key={price.key} price={price} />)}</ul>
    {!visible.length && <p className={subtle}>{t('এই নির্বাচনের জন্য যাচাই করা দর নেই।', 'No verified prices for this selection.')}</p>}
    {visible.length > 8 && <button type="button" className="mb-3 block text-sm font-semibold text-emerald-800 underline" onClick={() => setExpanded(value => !value)}>{expanded ? t('কম দেখুন', 'Show fewer') : t('আরও যাচাই করা দর দেখুন', 'Show more verified prices') + ' (' + (visible.length - 8) + ')'}</button>}
    <a className={link} href={data?.market_directory || dam} target="_blank" rel="noreferrer">{t('কৃষি বিপণন অধিদপ্তরের দৈনিক বাজারদর খুলুন', 'Open the Department of Agricultural Marketing daily prices')}</a>
  </section>
}