import test from 'node:test';
import assert from 'node:assert/strict';
import { matchesSeasonalLocation, forecastDistrictKey } from '../src/api/seasonalCoverage.ts';

const aliases = [
  ['Jashore', 'Jessore'], ['Jhalokati', 'Jhalokathi'],
  ['Netrakona', 'Netrokona'], ['Chapainababganj', 'Chapainawabganj'],
];
for (const [source, selector] of aliases) {
  test(source + ' matches ' + selector + ' in both directions', () => {
    assert.equal(forecastDistrictKey(source), forecastDistrictKey(selector));
    assert.ok(matchesSeasonalLocation({crop:'Rice', district:source}, 'rice', selector));
    assert.ok(matchesSeasonalLocation({crop:'Rice', district:selector}, 'Rice', source));
  });
}
test('a forecast is never borrowed from another crop or district', () => {
  assert.equal(matchesSeasonalLocation({crop:'Rice', district:'Dhaka'}, 'Jute', 'Dhaka'), false);
  assert.equal(matchesSeasonalLocation({crop:'Rice', district:'Dhaka'}, 'Rice', 'Rangpur'), false);
});
