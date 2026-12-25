import test from 'node:test';
import assert from 'node:assert/strict';
import { calculateProfit, getProfitOutcome, minimumBreakEvenQuote, getLossReview } from '../src/features/marketProfit.ts';

const inputs = { crop: 'Potato', district: 'Rangpur', season: 'Rabi', hectares: 1, yield_t_ha: 25.626,
  price_bdt_kg: 20, production_bdt: 300000, selling_bdt: 20000, quote_date: '2026-12-25', source: 'Illustrative demo' };

test('demo profit displays an explicitly positive estimated amount', () => {
  const result = calculateProfit(inputs);
  assert.equal(result.harvest_kg, 25626);
  assert.equal(result.revenue_bdt, 512520);
  assert.deepEqual(getProfitOutcome(result.profit_bdt), {outcome: 'profit', amount_bdt: 192520});
  assert.equal(minimumBreakEvenQuote(result.break_even_bdt_kg), 12.49);
  assert.equal(getLossReview(inputs), null);
});

test('50 taka cost and 40 taka sales is clearly a 10 taka loss', () => {
  const loss = {...inputs, hectares: 1, yield_t_ha: 0.001, price_bdt_kg: 40, production_bdt: 40, selling_bdt: 10};
  assert.deepEqual(getProfitOutcome(calculateProfit(loss).profit_bdt), {outcome: 'loss', amount_bdt: 10});
  assert.deepEqual(getLossReview(loss), {minimum_quote_bdt_kg: 50, maximum_total_cost_bdt: 40, shortfall_bdt: 10});
});

test('break-even and signed near-zero values are displayed without confusing negative zero', () => {
  assert.deepEqual(getProfitOutcome(calculateProfit({...inputs, hectares: 1, yield_t_ha: 0.001, price_bdt_kg: 50, production_bdt: 40, selling_bdt: 10}).profit_bdt), {outcome: 'break-even', amount_bdt: 0});
  assert.deepEqual(getProfitOutcome(-0.002), {outcome: 'break-even', amount_bdt: 0});
  assert.deepEqual(getProfitOutcome(-0.01), {outcome: 'loss', amount_bdt: 0.01});
});

test('minimum quote rounds upward and zero-harvest loss does not invent a selling price', () => {
  assert.equal(minimumBreakEvenQuote(12.481), 12.49);
  assert.deepEqual(getLossReview({...inputs, yield_t_ha: 0}), {minimum_quote_bdt_kg: null, maximum_total_cost_bdt: 0, shortfall_bdt: 320000});
});