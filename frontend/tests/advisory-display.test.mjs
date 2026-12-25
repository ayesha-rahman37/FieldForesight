import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareAdvisoryDisplay } from '../src/features/forecast/advisoryDisplay.ts';

const repeated = 'একটানা ২৫°C-এর বেশি তাপমাত্রায় আলুর কন্দ গঠন কমতে পারে।';
const source = { name: 'BAMIS potato guidance', url: 'https://www.bamis.gov.bd/en/thresholds/1/all/52/' };
const item = { kind: 'do', text: repeated, rule_ids: ['C-T6'], sources: [source], verified: false };

test('one rendered checklist action retains source, rule ID and verification', () => {
  const view = prepareAdvisoryDisplay(repeated, [repeated, repeated], [item], repeated);
  assert.deepEqual(view.summaryLines, []);
  assert.deepEqual(view.ruleOnlyItems, []);
  assert.deepEqual(view.actionItems, [repeated]);
  assert.deepEqual(view.rulesForAction(repeated), [item]);
  assert.equal(view.precautionText, '');
});
test('unique summary and dont advice stay visible, but dont aggregate is not repeated', () => {
  const warning = {kind:'dont', text:'Avoid this action.', rule_ids:['W1'], verified:false};
  const other = {kind:'dont', text:'Avoid that action.', rule_ids:['W2'], verified:false};
  const view = prepareAdvisoryDisplay('General context.\n'+ repeated, [repeated], [item, warning, other], warning.text + ' ' + other.text);
  assert.deepEqual(view.summaryLines,['General context.']);
  assert.equal(view.ruleOnlyItems.length,2);
  assert.equal(view.precautionText,'');
});
test('duplicate rule text merges all provenance, retaining unverified status', () => {
  const view = prepareAdvisoryDisplay('', [repeated], [item, {...item, rule_ids:['C-T7'], sources:[source], verified:true}], 'Different warning');
  const rule = view.rulesForAction(repeated)[0];
  assert.deepEqual(rule.rule_ids,['C-T6','C-T7']);
  assert.deepEqual(rule.sources,[source]);
  assert.equal(rule.verified,false);
  assert.equal(view.precautionText,'Different warning');
});
