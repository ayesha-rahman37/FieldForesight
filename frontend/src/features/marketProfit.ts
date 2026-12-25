export type ProfitInputs = {
  crop: string; district: string; season: string;
  hectares: number; yield_t_ha: number; price_bdt_kg: number;
  production_bdt: number; selling_bdt: number; quote_date: string; source: string;
};
export function localDate() {
  return new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Dhaka', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date());
}
export function calculateProfit(input: ProfitInputs) {
  const harvest_kg = input.hectares * input.yield_t_ha * 1000;
  const revenue_bdt = harvest_kg * input.price_bdt_kg;
  const cost = input.production_bdt + input.selling_bdt;
  return {harvest_kg, revenue_bdt, profit_bdt: revenue_bdt - cost,
    break_even_bdt_kg: harvest_kg > 0 ? cost / harvest_kg : null};
}

export type ProfitOutcome = 'profit' | 'loss' | 'break-even';

/** Classify the amount as displayed to the nearest paisa, avoiding a negative zero. */
export function getProfitOutcome(profit: number): {outcome: ProfitOutcome; amount_bdt: number} {
  const amount_bdt = Math.round((Math.abs(profit) + Number.EPSILON) * 100) / 100;
  return {outcome: amount_bdt === 0 ? 'break-even' : profit < 0 ? 'loss' : 'profit', amount_bdt};
}

/** Round a minimum quote up, never below the theoretical break-even price. */
export function minimumBreakEvenQuote(value: number | null) {
  return value === null ? null : Math.ceil(value * 100) / 100;
}

/** The cost ceiling is the most the farmer can spend at the given yield and quote without loss. */
export function getLossReview(input: ProfitInputs) {
  const result = calculateProfit(input);
  if (getProfitOutcome(result.profit_bdt).outcome !== 'loss') return null;
  return {
    minimum_quote_bdt_kg: minimumBreakEvenQuote(result.break_even_bdt_kg),
    maximum_total_cost_bdt: Math.floor(result.revenue_bdt * 100) / 100,
    shortfall_bdt: getProfitOutcome(result.profit_bdt).amount_bdt,
  };
}