// Dataset district names differ from the canonical API selector names.
const DISTRICT_ALIASES: Record<string, string> = {
  bogra: 'bogura', barisal: 'barishal', chittagong: 'chattogram', comilla: 'cumilla',
  jhalokati: 'jhalokathi', khagrachari: 'khagrachhari', kishorganj: 'kishoreganj',
  maulvibazar: 'moulvibazar', nawabganj: 'chapainawabganj',
  chapainababganj: 'chapainawabganj', netrakona: 'netrokona',
  sirajgonj: 'sirajganj', jashore: 'jessore',
};

export function forecastDistrictKey(value: string): string {
  const key = value.trim().toLowerCase();
  return DISTRICT_ALIASES[key] || key;
}

export function matchesSeasonalLocation(
  forecast: { crop: string; district: string },
  crop: string,
  district: string,
): boolean {
  return forecast.crop.trim().toLowerCase() === crop.trim().toLowerCase()
    && forecastDistrictKey(forecast.district) === forecastDistrictKey(district);
}
