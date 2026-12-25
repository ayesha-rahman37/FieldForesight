import type {WeatherForecastResponse} from '../../api/weather';

export function scenarioPlanning(baselineYield:number,rainPct:number,tempShift:number,yieldPct:number,weather:WeatherForecastResponse|null) {
  const finite=(x:number|null):x is number=>typeof x==='number' && Number.isFinite(x);
  const complete=(d:{sample_count?:number|null})=>d.sample_count==null || d.sample_count>=8;
  const dates=weather?.available?weather.daily.filter(complete):[];
  const tempDay=dates.find(d=>finite(d.temperature_max));
  const rainDay=dates.find(d=>finite(d.precipitation_mm));
  const baselineRainfallMm=rainDay && finite(rainDay.precipitation_mm)?rainDay.precipitation_mm:null;
  const baselineTemperatureC=tempDay && finite(tempDay.temperature_max)?tempDay.temperature_max:null;
  return {
    rainfallPercentOfBaseline:100+rainPct,
    rainfallDate:rainDay?.date??null,
    baselineRainfallMm,
    rainfallMm:baselineRainfallMm===null?null:baselineRainfallMm*(100+rainPct)/100,
    temperatureDate:tempDay?.date??null,
    baselineTemperatureC,
    temperatureC:baselineTemperatureC===null?null:baselineTemperatureC+tempShift,
    planningYield:Math.max(0,baselineYield*(1+yieldPct/100)),
  };
}
