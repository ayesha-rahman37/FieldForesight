import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeMarketPrices, selectMarketPrices} from '../src/features/marketPriceMerge.ts';
import {series} from '../src/features/marketReferenceData.ts';
const today = '2026-12-25';
const live = {crop:'Rice', product:'Milled coarse rice (Guti Swarna)', product_bn:'মোটা চাল', tier:'wholesale',
  district:'Dhaka', market:'Dhaka', market_bn:'ঢাকা', date:'2026-12-24', min:39, max:44, unit:'BDT/kg',
  url:'https://mofood.gov.bd/market', source:'Ministry of Food / DAM'};
test('one quote for same product, location and tier despite source naming variation', () => {
  const prices=mergeMarketPrices([live],series,today);
  const rice=prices.filter(x=>x.latest.crop==='Rice' && x.latest.market==='Dhaka' && x.latest.tier==='wholesale');
  assert.equal(rice.length,1); assert.equal(rice[0].latest.origin,'automatic');
  assert.equal(rice[0].latest.date,'2026-12-24'); assert.equal(rice[0].previous.date,'2026-12-08');
  assert.equal(rice[0].recent,true); assert.equal(rice[0].conflict,undefined);
});
test('newest publication wins even if the automated source is older; historical and stale stay distinct', () => {
  const prices=mergeMarketPrices([{...live,date:'2026-12-07',min:80,max:90}],series,today);
  const row=prices.find(x=>x.latest.crop==='Rice' && x.latest.market==='Dhaka' && x.latest.tier==='wholesale');
  assert.equal(row.latest.origin,'saved'); assert.equal(row.latest.low,39);
  const historic=prices.find(x=>x.latest.tier==='harvest-time');
  assert.equal(historic.recent,false);
  assert.equal(prices.find(x=>x.latest.market==='Gobindaganj Bazar').recent,false);
});
test('same-day disagreement is explicit; future or invalid-unit rows do not overwrite verified reports', () => {
  const prices=mergeMarketPrices([{...live,min:42,max:45}, {...live,date:'2026-12-26'}, {...live,unit:'BDT/40kg',date:'2026-12-25'}],series,today);
  const row=prices.find(x=>x.latest.crop==='Rice' && x.latest.market==='Dhaka' && x.latest.tier==='wholesale');
  assert.equal(row.latest.date,'2026-12-24'); assert.equal(row.latest.low,42); assert.equal(row.conflict.low,39);
});
test('selected crop has no local claim where unavailable and most recent quotes precede historical', () => {
  const prices=mergeMarketPrices([],series,today);
  const filtered=selectMarketPrices(prices,'Potato','Rangpur',false);
  assert.equal(filtered.localRecent,false); assert(filtered.visible.every(x=>x.latest.crop==='Potato'));
  assert.equal(filtered.visible[0].recent,true); assert.equal(filtered.visible.at(-1).latest.tier,'harvest-time');
  assert(selectMarketPrices(prices,'Potato','Dhaka',true).visible.some(x=>x.latest.crop==='Rice'));
});