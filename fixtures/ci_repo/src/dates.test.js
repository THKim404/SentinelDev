const { test } = require('node:test');
const assert = require('node:assert/strict');
const { formatDue } = require('./dates');
for (const [input, expected] of [
  ['2026-11-30T23:00:00Z', '2026-11-30'],
  ['2026-12-31T23:59:59Z', '2026-12-31'],
  ['2024-02-29T23:30:00Z', '2024-02-29'],
  ['2026-01-01T00:00:00Z', '2026-01-01'],
  ['2026-07-09T12:00:00+02:00', '2026-07-09'],
  ['2026-01-01T01:00:00+14:00', '2025-12-31'],
]) test(input, () => assert.equal(formatDue(input), expected));
