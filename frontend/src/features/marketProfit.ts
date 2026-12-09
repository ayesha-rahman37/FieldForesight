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
