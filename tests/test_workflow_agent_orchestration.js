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
  'validar_envio_cotizacion_pdf',
].sort());
for (const name of agentTools) {
  assert.equal(connections[name].ai_tool[0][0].index, 0,
    'all agent tools connect to the single Tool input');
}
assert.deepEqual(connections['BoletoAI Agent'].main[0][0].node, 'Preparar envío PDF');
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
const agentResult = { output: 'El PDF está listo para enviarse tras la confirmación.', intermediateSteps: [
  { action: { tool: 'consultar_catalogo_eventos' }, observation: [catalogRow] },
  { action: { tool: 'calcular_cotizacion_exacta' }, observation: [quoteRow] },
  { action: { tool: 'validar_envio_cotizacion_pdf' }, observation: [{
    cotizacion_id: 'b0a00000-0000-4000-8000-000000000002', session_id: 'session-1',
    nombre_completo: 'Cliente Ficticio BoletoAI', confirmacion_explicita: true,
  }] },
] };
const formatted = require('node:vm').runInNewContext(`(function(){${formatter}\n})()`, {
  $: (name) => name === 'Validar contrato'
    ? { first: () => ({ json: { session_id: 'session-1' } }) }
    : { first: () => ({ json: agentResult }) },
  $input: { first: () => ({ json: {} }) },
})[0].json.response_body;
assert.equal(JSON.stringify(formatted.herramientas_usadas), JSON.stringify([
  'consultar_catalogo_eventos', 'calcular_cotizacion_exacta', 'validar_envio_cotizacion_pdf',
]));
assert.equal(formatted.propuesta_reserva.cotizacion_id, 'QUOTE-1');
assert.equal(formatted.propuesta_reserva.total_pagar, quoteRow.total_pagar);
assert.equal(formatted.respuesta, agentResult.output);

const prepareDelivery = nodes['Preparar envío PDF'].parameters.jsCode;
const prepared = require('node:vm').runInNewContext(`(function(){${prepareDelivery}\n})()`, {
  $: (name) => name === 'BoletoAI Agent'
    ? { first: () => ({ json: agentResult }) }
    : { first: () => ({ json: { session_id: 'session-1' } }) },
  $input: { first: () => ({ json: agentResult }) },
})[0].json;
assert.equal(prepared.should_send, true);
assert.deepEqual(JSON.parse(JSON.stringify(prepared.delivery_request)), {
  accion: 'enviar_cotizacion_telegram', session_id: 'session-1',
  cotizacion_id: 'b0a00000-0000-4000-8000-000000000002',
  nombre_completo: 'Cliente Ficticio BoletoAI', confirmacion_explicita: true,
});

const deliveryFormatter = nodes['Adjuntar resultado de envío PDF'].parameters.jsCode;
const deliveryResult = require('node:vm').runInNewContext(`(function(){${deliveryFormatter}\n})()`, {
  $: () => ({ first: () => ({ json: { http_status: 200, response_body: {
    status: 'ok', session_id: 'session-1', herramientas_usadas: ['validar_envio_cotizacion_pdf'],
  } } }) }),
  $input: { first: () => ({ json: { estado: 'SENT', telegram_message_id: 9876 } }) },
})[0].json.response_body;
assert.deepEqual(JSON.parse(JSON.stringify(deliveryResult.resultado_envio_cotizacion)), {
  estado: 'SENT', telegram_message_id: 9876,
});
assert.equal(deliveryResult.herramientas_usadas.includes('enviar_cotizacion_telegram'), true);
assert.equal(deliveryResult.respuesta, 'Telegram confirmó el envío del PDF de demostración.');
assert.equal(connections['Preparar envío PDF'].main[0][0].node, 'Formatear respuesta API');
assert.equal(connections['Formatear respuesta API'].main[0][0].node, '¿Enviar PDF de cotización?');
assert.equal(connections['¿Enviar PDF de cotización?'].main[0][0].node, 'Enviar PDF por Telegram');
assert.equal(connections['¿Enviar PDF de cotización?'].main[1][0].node, 'Responder webhook');
assert.equal(connections['Enviar PDF por Telegram'].main[0][0].node, 'Adjuntar resultado de envío PDF');
assert.equal(connections['Adjuntar resultado de envío PDF'].main[0][0].node, 'Responder webhook');

const quote = nodes.calcular_cotizacion_exacta;
assert.match(quote.parameters.query, /public\.calcular_cotizacion_exacta/);
assert.match(quote.parameters.options.queryReplacement, /\$\('Validar contrato'\)\.first\(\)\.json\.session_id/);
assert.match(quote.parameters.options.queryReplacement, /\$fromAI\(/);
assert.deepEqual(quote.parameters.query.match(/\$\d/g), ['$1', '$2', '$3', '$4', '$5']);

const validationTool = nodes.validar_envio_cotizacion_pdf;
assert.equal(validationTool.type, 'n8n-nodes-base.postgresTool');
assert.match(validationTool.parameters.query, /public\.validar_envio_cotizacion_pdf/);
assert.match(validationTool.parameters.options.queryReplacement, /\$\('Validar contrato'\)\.first\(\)\.json\.session_id/);
assert.equal((validationTool.parameters.options.queryReplacement.match(/\$fromAI\(/g) || []).length, 2);
assert.match(validationTool.parameters.options.queryReplacement, /confirmo|autorizo/);
assert.equal(validationTool.credentials, undefined, 'repository workflow must not contain local credential IDs');
const sender = nodes['Enviar PDF por Telegram'];
assert.equal(sender.type, 'n8n-nodes-base.httpRequest');
assert.equal(sender.parameters.url, 'http://checkout:8000/checkout');
assert.match(sender.parameters.jsonBody, /delivery_request/);
assert.equal(sender.credentials, undefined, 'repository workflow must not contain local credential IDs');

const checkout = JSON.parse(fs.readFileSync(path.join(root, 'n8n/checkout.json'), 'utf8'));
const checkoutValidator = checkout.nodes.find((node) => node.name === 'Validar contrato de envío PDF').parameters.jsCode;
assert.doesNotMatch(checkoutValidator, /preparar_entrega_cotizacion|estado_entrega_cotizacion/);
assert.match(checkoutValidator, /enviar_cotizacion_telegram/);
const validateCheckout = new Function('$json', checkoutValidator);
const quoteRequest = { accion: 'enviar_cotizacion_telegram',
  session_id: 'b0a00000-0000-4000-8000-000000000001',
  cotizacion_id: 'b0a00000-0000-4000-8000-000000000002',
  nombre_completo: 'Cliente Ficticio', confirmacion_explicita: true };
assert.deepEqual(validateCheckout({ body: quoteRequest })[0].json.body, quoteRequest);
for (const action of ['preparar', 'estado', 'confirmar']) {
  assert.throws(() => validateCheckout({ body: { ...quoteRequest, accion: action } }), /Unsupported checkout action/);
}
assert.throws(() => validateCheckout({ body: { ...quoteRequest, confirmacion_explicita: false } }), /Invalid confirmed quote PDF request/);
const dashboardRequest = { accion: 'consultar_catalogo_dashboard' };
assert.deepEqual(validateCheckout({ body: dashboardRequest })[0].json.body, dashboardRequest);
assert.throws(() => validateCheckout({ body: { ...dashboardRequest, ciudad: 'Bogotá' } }),
  /Dashboard catalog accepts no filters/);

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'n8n-quote-merge-'));
try {
  const existingPath = path.join(temp, 'existing.json');
  const templatePath = path.join(temp, 'template.json');
  const checkoutPath = path.join(temp, 'checkout.json');
  const outputPath = path.join(temp, 'output.json');
  const credential = { id: 'synthetic-header-id', name: 'BoletoAI Webhook Header' };
  const postgresCredential = { id: 'synthetic-postgres-id', name: 'BoletoAI PostgreSQL Tools' };
  const openRouterCredential = { id: 'synthetic-openrouter-id', name: 'OpenRouter API' };
  const geminiCredential = { id: 'synthetic-gemini-id', name: 'Google Gemini API' };
  const syntheticCheckout = structuredClone(checkout);
  syntheticCheckout.nodes[0].credentials = { httpHeaderAuth: { ...credential } };
  syntheticCheckout.nodes[2].credentials = { httpHeaderAuth: { ...credential } };
  const existingDocument = { nodes: [
    { name: 'BoletoAI Agent', type: nodes['BoletoAI Agent'].type,
      credentials: { httpHeaderAuth: { ...credential } } },
    { name: 'calcular_cotizacion_exacta', type: nodes.calcular_cotizacion_exacta.type,
      credentials: { postgres: { ...postgresCredential } } },
    { name: 'OpenRouter Chat Model - Fallback', type: nodes['OpenRouter Chat Model'].type,
      credentials: { openRouterApi: { ...openRouterCredential } } },
    { name: 'Google Gemini Chat Model', type: nodes['Google Gemini Chat Model - Fallback'].type,
      credentials: { googlePalmApi: { ...geminiCredential } } },
  ] };
  fs.writeFileSync(existingPath, JSON.stringify(existingDocument));
  fs.writeFileSync(templatePath, JSON.stringify(workflow));
  fs.writeFileSync(checkoutPath, JSON.stringify(syntheticCheckout));
  const runMerge = () => spawnSync(process.execPath,
    [path.join(root, 'scripts/merge_n8n_workflow_credentials.js'), existingPath, templatePath,
      checkoutPath, credential.id, outputPath], { encoding: 'utf8' });
  const mergedResult = runMerge();
  assert.equal(mergedResult.status, 0, mergedResult.stderr);
  const merged = JSON.parse(fs.readFileSync(outputPath, 'utf8'));
  const mergedNodes = Object.fromEntries(merged.nodes.map((node) => [node.name, node]));
  assert.deepEqual(mergedNodes['Enviar PDF por Telegram'].credentials.httpHeaderAuth, credential);
  assert.deepEqual(mergedNodes.validar_envio_cotizacion_pdf.credentials.postgres, postgresCredential);
  assert.deepEqual(mergedNodes['OpenRouter Chat Model'].credentials.openRouterApi, openRouterCredential);
  assert.deepEqual(mergedNodes['Google Gemini Chat Model - Fallback'].credentials.googlePalmApi, geminiCredential);
  for (const [name, node] of Object.entries(mergedNodes)) {
    if (name !== 'Enviar PDF por Telegram') {
      assert.notEqual(node.credentials?.httpHeaderAuth?.id, credential.id);
    }
  }
  assert.deepEqual(mergedNodes.calcular_cotizacion_exacta.credentials.postgres, postgresCredential);

  const runtimeModelNames = structuredClone(existingDocument);
  runtimeModelNames.nodes.find((node) => node.name === 'OpenRouter Chat Model - Fallback').name = 'OpenRouter Chat Model';
  runtimeModelNames.nodes.find((node) => node.name === 'Google Gemini Chat Model').name = 'Google Gemini Chat Model - Fallback';
  fs.writeFileSync(existingPath, JSON.stringify(runtimeModelNames));
  const mergedAfterProviderSwap = runMerge();
  assert.equal(mergedAfterProviderSwap.status, 0, mergedAfterProviderSwap.stderr);
  const swappedNodes = Object.fromEntries(JSON.parse(fs.readFileSync(outputPath, 'utf8')).nodes.map((node) => [node.name, node]));
  assert.deepEqual(swappedNodes['OpenRouter Chat Model'].credentials.openRouterApi, openRouterCredential);
  assert.deepEqual(swappedNodes['Google Gemini Chat Model - Fallback'].credentials.googlePalmApi, geminiCredential);
  fs.writeFileSync(existingPath, JSON.stringify(existingDocument));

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
