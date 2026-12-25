import test from 'node:test';
import assert from 'node:assert/strict';
import {scenarioPlanning} from '../src/features/forecast/scenarioPlanning.ts';

test('climate sliders show relative weather conditions and do not change yield',()=>{
 const baseline=25.626;
 const weather={available:true,daily:[{date:'2026-12-25',sample_count:2,temperature_max:99,precipitation_mm:99},{date:'2026-12-26',sample_count:8,temperature_max:26,precipitation_mm:5}]};
 const result=scenarioPlanning(baseline,-20,2,0,weather);
 assert.equal(result.rainfallPercentOfBaseline,80);
 assert.equal(result.rainfallMm,4);
 assert.equal(result.temperatureC,28);
 assert.equal(result.temperatureDate,'2026-12-26');
 assert.equal(result.planningYield,baseline);
});
test('missing rain totals do not invent millimetres and yield assumption remains independent',()=>{
 const weather={available:true,daily:[{date:'2026-12-26',sample_count:8,temperature_max:26,precipitation_mm:null}]};
 const result=scenarioPlanning(20,25,-1,-25,weather);
 assert.equal(result.rainfallPercentOfBaseline,125);
 assert.equal(result.rainfallMm,null);
 assert.equal(result.temperatureC,25);
 assert.equal(result.planningYield,15);
 assert.equal(scenarioPlanning(20,0,0,-25,null).planningYield,15);
});
test('when weather unavailable, preserve relative assumptions and do not invent baseline',()=>{
 const r=scenarioPlanning(4,10,1,0,null);
 assert.equal(r.rainfallPercentOfBaseline,110);
 assert.equal(r.rainfallMm,null);
 assert.equal(r.temperatureC,null);
 assert.equal(r.planningYield,4);
});
