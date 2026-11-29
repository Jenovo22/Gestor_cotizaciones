#!/usr/bin/env node
'use strict';

let rows;
try {
  rows = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
} catch {
  console.error('Invalid checkout credential query result');
  process.exit(1);
}

if (!Array.isArray(rows) || rows.length !== 1 || typeof rows[0] !== 'string'
    || !/^[a-zA-Z0-9-]+$/.test(rows[0])) {
  console.error('Expected exactly one BoletoAI Webhook Header credential');
  process.exit(1);
}

process.stdout.write(rows[0]);
