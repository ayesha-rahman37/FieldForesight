export type LiveMarketQuote = {
  crop: string; product: string; product_bn: string; tier: 'wholesale' | 'retail';
  district: string; market?: string; market_bn?: string; source?: string;
  date: string; min: number; max: number; unit: string; url: string;
};
type Tier = 'wholesale' | 'retail' | 'farmgate' | 'harvest-time';
export type MarketReferenceSeries = {
  crop: string; product: string; bn: string; district: string; market: string; marketBn: string; type: string;
  prices: Array<{date: string; low: number; high: number; source: string; url: string}>;
};
type Observation = {
  crop: string; product: string; productBn: string; district: string; market: string; marketBn: string; tier: Tier;
  date: string; low: number; high: number; source: string; url: string;
  origin: 'automatic' | 'saved';
};
export type MarketPrice = {key: string; latest: Observation; previous?: Observation; conflict?: Observation; recent: boolean};
const norm = (value: string) => value.normalize('NFKC').trim().toLowerCase().replace(/\s+/g, ' ');
const productKey = (value: string) => {
  const key = norm(value);
  // The two government source parsers name this exact commodity differently.
  return key === 'milled coarse rice (guti swarna)' ? 'coarse milled rice (guti swarna)' : key;
};
export function marketAge(date: string, today: string) {
  return Math.floor((Date.parse(today) - Date.parse(date)) / 86_400_000);
}
export function mergeMarketPrices(automatic: LiveMarketQuote[], saved: MarketReferenceSeries[], today: string): MarketPrice[] {
  const observations: Observation[] = [];
  for (const row of automatic) {
    if (row.unit !== 'BDT/kg') continue;
    observations.push({crop: row.crop, product: row.product, productBn: row.product_bn,
      district: row.district, market: row.market || row.district, marketBn: row.market_bn || row.district,
      tier: row.tier, date: row.date, low: row.min, high: row.max,
      source: row.source || 'Ministry of Food / DAM', url: row.url, origin: 'automatic'});
  }
  for (const row of saved) {
    const tier = norm(row.type) as Tier;
    if (!['wholesale', 'retail', 'farmgate', 'harvest-time'].includes(tier)) continue;
    for (const point of row.prices) observations.push({crop: row.crop, product: row.product,
      productBn: row.bn, district: row.district, market: row.market, marketBn: row.marketBn,
      tier, ...point, origin: 'saved'});
  }
  const groups = new Map<string, Observation[]>();
  for (const row of observations) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(row.date) || !Number.isFinite(Date.parse(row.date)) || row.date > today
      || !Number.isFinite(row.low) || !Number.isFinite(row.high) || row.low <= 0 || row.high < row.low
      || !row.url || !row.product || !row.market) continue;
    const key = JSON.stringify([norm(row.crop), productKey(row.product), norm(row.district), norm(row.market), row.tier]);
    const group = groups.get(key) || [];
    group.push(row);
    groups.set(key, group);
  }
  return [...groups].map(([key, rows]) => {
    // The newest dated publication wins. At the same date prefer the automatic observation,
    // without treating fetch time as publication time or erasing a discrepancy.
    rows.sort((a, b) => b.date.localeCompare(a.date)
      || Number(b.origin === 'automatic') - Number(a.origin === 'automatic'));
    const latest = rows[0];
    const previous = rows.find(row => row.date < latest.date);
    const conflict = rows.find(row => row.date === latest.date && (row.low !== latest.low || row.high !== latest.high));
    return {key, latest, previous, conflict, recent: latest.tier !== 'harvest-time' && marketAge(latest.date, today) <= 7};
  });
}

export function selectMarketPrices(prices: MarketPrice[], crop: string, district: string, showAll: boolean) {
  const cropKey = norm(crop), districtKey = norm(district);
  const related = prices.filter(({latest}) => !cropKey || norm(latest.crop) === cropKey || (cropKey === 'paddy' && norm(latest.crop) === 'rice'));
  const pool = showAll ? prices : related;
  // Current local quotes first, then other recent reports, and dated/benchmark context last.
  const weight = (row: MarketPrice) => row.recent ? 0 : row.latest.tier === 'harvest-time' ? 2 : 1;
  const local = (row: MarketPrice) => !!districtKey && norm(row.latest.district) === districtKey;
  return {
    related,
    localRecent: related.some(row => row.recent && local(row)),
    visible: [...pool].sort((a,b) => weight(a) - weight(b) || Number(local(b)) - Number(local(a))
      || b.latest.date.localeCompare(a.latest.date) || a.latest.product.localeCompare(b.latest.product)),
  };
}