#!/usr/bin/env node
'use strict';

const fs = require('node:fs');

const [mode, credentialId, credentialName, existingPath] = process.argv.slice(2);
const stableId = 'BoletoAIDemoCheckout';
const credentialType = 'httpHeaderAuth';
const credentialNodeNames = new Set(['Webhook compra demo', 'Servicio de compra']);

function fail(message) {
  console.error(message);
  process.exit(1);
}

function parse(text, label) {
  try {
    return JSON.parse(text);
  } catch {
    fail(`Invalid ${label} JSON`);
  }
}

if (!['install', 'update'].includes(mode)) fail('Mode must be install or update');
if (!/^[a-zA-Z0-9-]+$/.test(credentialId || '') || credentialName !== 'BoletoAI Webhook Header') {
  fail('Expected the BoletoAI Webhook Header credential');
}

const template = parse(fs.readFileSync(0, 'utf8'), 'template');
if (template.id !== stableId) fail('Template workflow ID does not match the stable checkout ID');
if (!Array.isArray(template.nodes)) fail('Template nodes are missing');
if (template.nodes.some(node => node.credentials)) fail('Template must not contain credential bindings');

let existing;
const preservedBindings = new Map();
if (mode === 'update') {
  if (!existingPath) fail('Update mode requires the existing workflow export');
  const exported = parse(fs.readFileSync(existingPath, 'utf8'), 'existing workflow');
  const workflows = Array.isArray(exported) ? exported : [exported];
  if (workflows.length !== 1 || !workflows[0] || typeof workflows[0] !== 'object'
      || workflows[0].id !== stableId) {
    fail('Existing workflow export must contain exactly the stable checkout ID');
  }
  existing = workflows[0];
  if (existing.id !== stableId) fail('Refusing to update a workflow with a different ID');
  if (!Array.isArray(existing.nodes)) fail('Existing workflow nodes are missing');
  const existingByName = new Map(existing.nodes.map(node => [node.name, node]));
  for (const node of template.nodes) {
    if (!credentialNodeNames.has(node.name)) continue;
    const binding = existingByName.get(node.name)?.credentials?.[credentialType];
    if (!binding || binding.name !== credentialName || binding.id !== credentialId) {
      fail(`Existing ${node.name} credential binding does not match the resolved credential`);
    }
    preservedBindings.set(node.name, binding);
  }
}

for (const node of template.nodes) {
  if (!credentialNodeNames.has(node.name)) continue;
  const binding = mode === 'update'
    ? preservedBindings.get(node.name)
    : { id: credentialId, name: credentialName };
  node.credentials = { [credentialType]: { id: binding.id, name: binding.name } };
}

process.stdout.write(JSON.stringify(template));
