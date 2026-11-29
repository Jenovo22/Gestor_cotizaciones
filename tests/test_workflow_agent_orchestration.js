const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const workflow = JSON.parse(fs.readFileSync(path.join(root, 'n8n/workflow.json'), 'utf8'));
const nodes = Object.fromEntries(workflow.nodes.map((node) => [node.name, node]));
const connections = workflow.connections;
const agentTools = Object.entries(connections).filter(([, edge]) =>
  edge.ai_tool?.some((branch) => branch.some((tool) => tool.node === 'BoletoAI Agent'))
).map(([name]) => name).sort();

assert.deepEqual(agentTools, [
  'calcular_cotizacion_exacta',
  'consultar_catalogo_eventos',
  'estado_entrega_cotizacion',
  'preparar_entrega_cotizacion',
].sort());
for (const name of agentTools) {
  assert.equal(connections[name].ai_tool[0][0].index, 0,
    'all agent tools connect to the single Tool input');
}
assert.deepEqual(connections['BoletoAI Agent'].main[0][0].node, 'Formatear respuesta API');
for (const forbidden of ['Calcular cotización determinista', 'Formatear cotización determinista']) {
  assert.equal(JSON.stringify(connections).includes(forbidden), false, `${forbidden} must be disconnected`);
  assert.equal(nodes[forbidden], undefined, `${forbidden} must not exist as a parallel write path`);
}

const catalogRow = { evento_id: 'EVENT-1', nombre_evento: 'Show (DEMO)', localidad: 'Platea',
  fecha_hora: '2030-01-01T20:00:00Z', ciudad: 'Bogotá', recinto: 'Teatro', aforo_disponible: 12, precio_base: 100 };
const quoteRow = { cotizacion_id: 'QUOTE-1', evento_id: 'EVENT-1', localidad: 'Platea', cantidad: 2,
  subtotal: 200, tarifa_servicio: 24, iva_servicio: 5, descuento: 0, total_pagar: 229,
  moneda: 'COP', vence_en: '2030-01-01T00:15:00Z' };
const formatter = nodes['Formatear respuesta API'].parameters.jsCode;
const agentResult = { output: 'Enlace creado; pulsa Start y luego vuelve al chat.', intermediateSteps: [
  { action: { tool: 'consultar_catalogo_eventos' }, observation: [catalogRow] },
  { action: { tool: 'calcular_cotizacion_exacta' }, observation: [quoteRow] },
  { action: { tool: 'preparar_entrega_cotizacion' }, observation: { estado: 'PENDING', enlace: 'https://t.me/demo' } },
] };
const formatted = require('node:vm').runInNewContext(`(function(){${formatter}\n})()`, {
  $: (name) => name === 'Validar contrato'
    ? { first: () => ({ json: { session_id: 'session-1' } }) }
    : { first: () => ({ json: agentResult }) },
  $input: { first: () => ({ json: {} }) },
})[0].json.response_body;
assert.equal(JSON.stringify(formatted.herramientas_usadas), JSON.stringify([
  'consultar_catalogo_eventos', 'calcular_cotizacion_exacta', 'preparar_entrega_cotizacion',
]));
assert.equal(formatted.propuesta_reserva.cotizacion_id, 'QUOTE-1');
assert.equal(formatted.propuesta_reserva.total_pagar, quoteRow.total_pagar);
assert.equal(formatted.respuesta, agentResult.output);

const deliveryFormatter = nodes['Adjuntar resultado de entrega'].parameters.jsCode;
const deliveryResult = require('node:vm').runInNewContext(`(function(){${deliveryFormatter}\n})()`, {
  $: (name) => name === 'BoletoAI Agent'
    ? { first: () => ({ json: { intermediateSteps: [
      { action: { tool: 'preparar_entrega_cotizacion' }, observation: JSON.stringify({
        estado: 'PENDING', intent_id: 'b0a00000-0000-4000-8000-000000000002',
        enlace: 'https://t.me/demo_bot?start=abcdefghijklmnopqrstuvwxyz123456', vence_en: '2030-01-01T00:05:00Z',
        chat_id: 'must-not-escape', telefono: 'must-not-escape',
      }) },
    ] } }) }
    : null,
  $input: { first: () => ({ json: { response_body: { status: 'ok' } } }) },
})[0].json.response_body;
assert.deepEqual(JSON.parse(JSON.stringify(deliveryResult.resultado_entrega_cotizacion)), {
  estado: 'PENDING', intent_id: 'b0a00000-0000-4000-8000-000000000002',
  vence_en: '2030-01-01T00:05:00Z', enlace: 'https://t.me/demo_bot?start=abcdefghijklmnopqrstuvwxyz123456',
});
assert.equal(deliveryFormatter.includes('chat_id'), false);
assert.equal(connections['Formatear respuesta API'].main[0][0].node, 'Adjuntar resultado de entrega');
assert.equal(connections['Adjuntar resultado de entrega'].main[0][0].node, 'Responder webhook');

const quote = nodes.calcular_cotizacion_exacta;
assert.match(quote.parameters.query, /public\.calcular_cotizacion_exacta/);
assert.match(quote.parameters.options.queryReplacement, /\$\('Validar contrato'\)\.first\(\)\.json\.session_id/);
assert.match(quote.parameters.options.queryReplacement, /\$fromAI\(/);
assert.deepEqual(quote.parameters.query.match(/\$\d/g), ['$1', '$2', '$3', '$4', '$5']);

for (const [name, action] of [
  ['preparar_entrega_cotizacion', 'preparar_entrega_cotizacion'],
  ['estado_entrega_cotizacion', 'estado_entrega_cotizacion'],
]) {
  const node = nodes[name];
  assert.equal(node.type, '@n8n/n8n-nodes-langchain.toolHttpRequest');
  assert.equal(node.typeVersion, 1);
  assert.equal(node.parameters.url, 'http://checkout:8000/checkout');
  assert.equal(node.parameters.authentication, 'genericCredentialType');
  assert.equal(node.parameters.genericAuthType, 'httpHeaderAuth');
  assert.equal(node.parameters.sendBody, true);
  assert.equal(node.parameters.specifyBody, 'json');
  assert.match(node.parameters.jsonBody, new RegExp(`accion:'${action}'`));
  assert.match(node.parameters.jsonBody, /\$\('Validar contrato'\)\.first\(\)\.json\.session_id/);
  assert.match(node.parameters.jsonBody, /cotizacion_id:'\{cotizacion_id\}'/);
  const placeholders = node.parameters.placeholderDefinitions.values;
  assert.equal(placeholders.length, 1,
    'model may supply only the quote identifier');
  assert.equal(placeholders[0].name, 'cotizacion_id');
  assert.equal(placeholders[0].type, 'string');
  assert.match(placeholders[0].description, /cotizacion_id|cotización/i);
  assert.doesNotMatch(node.parameters.jsonBody, /chat_id|telefono|mensaje|total_pagar/);
  assert.doesNotMatch(node.parameters.jsonBody, /\$fromAI\((?!'cotizacion_id')/);
  assert.equal(node.credentials, undefined, 'repository workflow must not contain local credential IDs');
}

const checkout = JSON.parse(fs.readFileSync(path.join(root, 'n8n/checkout.json'), 'utf8'));
const checkoutValidator = checkout.nodes.find((node) => node.name === 'Validar contrato de compra').parameters.jsCode;
assert.doesNotMatch(checkoutValidator, /'preparar'|'confirmar'|'estado'/);
assert.match(checkoutValidator, /preparar_entrega_cotizacion/);
assert.match(checkoutValidator, /estado_entrega_cotizacion/);
const validateCheckout = new Function('$json', checkoutValidator);
const quoteRequest = { accion: 'preparar_entrega_cotizacion',
  session_id: 'b0a00000-0000-4000-8000-000000000001',
  cotizacion_id: 'b0a00000-0000-4000-8000-000000000002' };
assert.deepEqual(validateCheckout({ body: quoteRequest })[0].json.body, quoteRequest);
for (const action of ['preparar', 'estado', 'confirmar']) {
  assert.throws(() => validateCheckout({ body: { ...quoteRequest, accion: action } }), /Unsupported checkout action/);
}

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'n8n-quote-merge-'));
try {
  const existingPath = path.join(temp, 'existing.json');
  const templatePath = path.join(temp, 'template.json');
  const checkoutPath = path.join(temp, 'checkout.json');
  const outputPath = path.join(temp, 'output.json');
  const credential = { id: 'synthetic-header-id', name: 'BoletoAI Webhook Header' };
  const syntheticCheckout = structuredClone(checkout);
  syntheticCheckout.nodes[0].credentials = { httpHeaderAuth: { ...credential } };
  syntheticCheckout.nodes[2].credentials = { httpHeaderAuth: { ...credential } };
  fs.writeFileSync(existingPath, JSON.stringify({ nodes: [{
    name: 'BoletoAI Agent', type: nodes['BoletoAI Agent'].type,
    credentials: { httpHeaderAuth: { ...credential } },
  }] }));
  fs.writeFileSync(templatePath, JSON.stringify(workflow));
  fs.writeFileSync(checkoutPath, JSON.stringify(syntheticCheckout));
  const runMerge = () => spawnSync(process.execPath,
    [path.join(root, 'scripts/merge_n8n_workflow_credentials.js'), existingPath, templatePath,
      checkoutPath, credential.id, outputPath], { encoding: 'utf8' });
  const mergedResult = runMerge();
  assert.equal(mergedResult.status, 0, mergedResult.stderr);
  const merged = JSON.parse(fs.readFileSync(outputPath, 'utf8'));
  const mergedNodes = Object.fromEntries(merged.nodes.map((node) => [node.name, node]));
  for (const name of ['preparar_entrega_cotizacion', 'estado_entrega_cotizacion']) {
    assert.deepEqual(mergedNodes[name].credentials.httpHeaderAuth, credential);
  }
  for (const [name, node] of Object.entries(mergedNodes)) {
    if (!['preparar_entrega_cotizacion', 'estado_entrega_cotizacion'].includes(name)) {
      assert.notEqual(node.credentials?.httpHeaderAuth?.id, credential.id);
    }
  }
  assert.equal(mergedNodes.calcular_cotizacion_exacta.credentials, undefined);

  for (const mutate of [
    (doc) => { doc.nodes[2].credentials.httpHeaderAuth.id = 'different-id'; },
    (doc) => { doc.nodes.pop(); },
    (doc) => { doc.nodes[2].credentials.httpHeaderAuth.name = 'Wrong credential'; },
  ]) {
    const invalid = structuredClone(syntheticCheckout);
    mutate(invalid);
    fs.writeFileSync(checkoutPath, JSON.stringify(invalid));
    const rejected = runMerge();
    assert.notEqual(rejected.status, 0);
  }
  const mismatchedResolvedId = spawnSync(process.execPath,
    [path.join(root, 'scripts/merge_n8n_workflow_credentials.js'), existingPath, templatePath,
      checkoutPath, 'another-synthetic-id', outputPath], { encoding: 'utf8' });
  assert.notEqual(mismatchedResolvedId.status, 0);
} finally {
  fs.rmSync(temp, { recursive: true, force: true });
}

process.stdout.write('workflow Agent quote orchestration tests passed\n');
