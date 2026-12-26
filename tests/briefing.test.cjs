'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const { validateBrief, notesFor, diagramFor } = require('../briefing/browser-agent.cjs');

function sample() {
  return {
    title: 'Test incident',
    summary: 'The on-call team rolled back a config change.',
    events: [
      { stage: 'detected', time: '10:00', title: 'Alert fired', note: 'The probe failed.' },
      { stage: 'investigated', time: '10:05', title: 'Change identified', note: 'The route was disabled.' },
      { stage: 'mitigated', time: '10:12', title: 'Config rolled back', note: 'The team restored the old config.' },
      { stage: 'resolved', time: '10:18', title: 'Recovery verified', note: 'Two probes passed.' },
    ],
  };
}

test('exports the browser observations as notes and an ordered diagram', () => {
  const brief = sample();
  validateBrief(brief);
  assert.match(notesFor(brief), /10:18 · Recovery verified\*\* — Two probes passed/);
  assert.match(diagramFor(brief), /detected.*--> investigated.*--> mitigated.*--> resolved/);
});

test('rejects a missing update and out-of-order timestamps', () => {
  const incomplete = sample();
  incomplete.events.pop();
  assert.throws(() => validateBrief(incomplete), /four incident stages/);
  const unordered = sample();
  unordered.events[1].time = '09:30';
  assert.throws(() => validateBrief(unordered), /timestamps must increase/);
});
