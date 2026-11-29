const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const workflow = JSON.parse(fs.readFileSync(path.join(root, 'n8n/workflow.json'), 'utf8'));
const nodes = Object.fromEntries(workflow.nodes.map((node) => [node.name, node]));
const evaluate = nodes['Evaluar requisitos deterministas de cotización'].parameters.jsCode;
const catalog = [
  { evento_id: 'EV-1', nombre_evento: 'Concierto Bogotá', localidad: 'Platea', aforo_disponible: 10, fecha_hora: '2030-01-01T00:00:00Z', recinto: 'Teatro' },
  { evento_id: 'EV-2', nombre_evento: 'Concierto Bogotá', localidad: 'General', aforo_disponible: 10, fecha_hora: '2030-02-01T00:00:00Z', recinto: 'Teatro' },
];
const demoRisas = { evento_id: 'RISAS-1', nombre_evento: 'Risas a 2.150 Metros (DEMO)', localidad: 'General',
  aforo_disponible: 10, fecha_hora: '2030-04-01T00:00:00Z', recinto: 'Teatro' };

function runEvaluation(message, rows = catalog) {
  const referenced = {
    'Validar contrato': { first: () => ({ json: { mensaje: message, session_id: 'session-1' } }) },
    'BoletoAI Agent': { first: () => ({ json: { output: 'Encontré estos eventos en el catálogo.', intermediateSteps: [
      { action: { tool: 'consultar_catalogo_eventos' }, observation: rows },
    ] } }) },
  };
  const context = {
    $: (name) => referenced[name],
    $input: { all: () => rows.map((json) => ({ json })) },
  };
  return vm.runInNewContext(`(function(){${evaluate}\n})()`, context)[0].json;
}

function runAgentFormatter(message, rows, output = 'Encontré estos eventos en el catálogo.') {
  const formatter = nodes['Formatear respuesta API'].parameters.jsCode;
  const agent = { output, intermediateSteps: [{ action: { tool: 'consultar_catalogo_eventos' }, observation: rows }] };
  return vm.runInNewContext(`(function(){${formatter}\n})()`, {
    $: (name) => name === 'Validar contrato'
      ? { first: () => ({ json: { session_id: 'session-1' } }) }
      : { first: () => ({ json: agent }) },
    $input: { first: () => ({ json: {} }) },
  })[0].json.response_body;
}

const unrelatedSameLocality = { evento_id: 'EV-3', nombre_evento: 'Obra de teatro', localidad: 'Platea',
  aforo_disponible: 10, fecha_hora: '2030-03-01T00:00:00Z', recinto: 'Sala' };
const unique = runEvaluation('Estoy comparando Concierto Bogotá en Platea para 2 entradas', [catalog[0], unrelatedSameLocality]);
assert.equal(unique.quote_ready, true, 'exploration/comparison with unique explicit values must be quote-ready');
assert.equal(unique.evento_id, 'EV-1');
assert.equal(unique.cantidad, 2);
for (const [message, rows] of [
  ['¿Qué eventos hay disponibles?', catalog],
  ['¿Qué conciertos hay en Bogotá?', [catalog[0]]],
]) {
  const result = runEvaluation(message, rows);
  assert.equal(result.quote_ready, false, 'discovery must not create a quote');
  const response = runAgentFormatter(message, rows);
  assert.equal(response.respuesta, 'Encontré estos eventos en el catálogo.', 'discovery must preserve the agent response');
  assert.deepEqual(response.evidencia_grounding.registros_consultados.map(({ evento_id, localidad }) => ({ evento_id, localidad })),
    rows.map(({ evento_id, localidad }) => ({ evento_id, localidad })));
  assert.deepEqual(response.evidencia_grounding.registros_consultados.map(({ nombre_evento, fecha_hora, ciudad, recinto }) => ({ nombre_evento, fecha_hora, ciudad, recinto })),
    rows.map(({ nombre_evento, fecha_hora, ciudad, recinto }) => ({ nombre_evento, fecha_hora, ciudad, recinto })));
  assert.equal(response.propuesta_reserva, null, 'discovery must not claim a quote');
}
const baseAlias = runEvaluation('Estoy comparando Risas a 2.150 Metros en General para 2 entradas', [demoRisas]);
assert.equal(baseAlias.quote_ready, true, 'a unique base event name may omit its descriptive parenthetical suffix');
assert.equal(baseAlias.evento_id, 'RISAS-1');
assert.equal(baseAlias.localidad, 'General');
assert.equal(baseAlias.cantidad, 2);
const sameBaseDifferentSuffix = { ...demoRisas, evento_id: 'RISAS-2', nombre_evento: 'Risas a 2.150 Metros (EN VIVO)' };
const ambiguousBase = runEvaluation('Estoy comparando Risas a 2.150 Metros en General para 2 entradas', [demoRisas, sameBaseDifferentSuffix]);
assert.equal(ambiguousBase.quote_ready, false, 'a base shared by multiple event IDs must clarify');
assert.equal(workflow.connections['BoletoAI Agent'].main[0][0].node, 'Consultar catálogo para cotización determinista');
assert.equal(workflow.connections.calcular_cotizacion_exacta.ai_tool.length, 0, 'quote must not be model-selected');
assert.equal(workflow.connections['¿Cotización determinista lista?'].main[1][0].node, 'Formatear respuesta API', 'non-ready requests must use the normal response formatter');

const prompt = fs.readFileSync(path.join(root, 'n8n/prompts/agent_system.md'), 'utf8').trim();
assert.equal(nodes['BoletoAI Agent'].parameters.options.systemMessage.trimEnd(), prompt, 'embedded workflow prompt must match the source prompt');

const ambiguous = runEvaluation('Concierto Bogotá en Platea para 2 entradas');
assert.equal(ambiguous.quote_ready, false, 'same event label across multiple catalog candidates must clarify');
assert.equal(ambiguous.response_body.propuesta_reserva, null);
const incomplete = runEvaluation('Concierto Bogotá en Platea');
assert.equal(incomplete.quote_ready, false, 'missing quantity must not invoke quote');
assert.equal(runAgentFormatter('Concierto Bogotá en Platea', [catalog[0]], '¿Cuántas entradas necesitás?').respuesta,
  '¿Cuántas entradas necesitás?', 'quote clarification must preserve the agent-specific question');

const formatter = nodes['Formatear cotización determinista'].parameters.jsCode;
const quote = { cotizacion_id: 'q-1', evento_id: 'EV-1', localidad: 'Platea', cantidad: 2,
  subtotal: 1000, tarifa_servicio: 120, iva_servicio: 23, descuento: 0, total_pagar: 1143,
  moneda: 'COP', vence_en: '2030-01-01T00:15:00Z' };
const formatted = vm.runInNewContext(`(function(){${formatter}\n})()`, {
  $: (name) => name === 'Evaluar requisitos deterministas de cotización'
    ? { first: () => ({ json: unique }) }
    : null,
  $input: { first: () => ({ json: quote }) },
})[0].json.response_body.propuesta_reserva;
assert.equal(formatted.total_pagar, quote.total_pagar);
assert.equal(formatted.subtotal, quote.subtotal);
assert.equal(formatted.evento_nombre, 'Concierto Bogotá');

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'n8n-merge-test-'));
try {
  const existingPath = path.join(temp, 'existing.json');
  const templatePath = path.join(temp, 'template.json');
  const outputPath = path.join(temp, 'output.json');
  const binding = { id: 'runtime-id', name: 'BoletoAI PostgreSQL Tools' };
  fs.writeFileSync(existingPath, JSON.stringify({ id: workflow.id, nodes: [{ name: 'calcular_cotizacion_exacta', type: 'n8n-nodes-base.postgresTool', credentials: { postgres: binding } }] }));
  const template = structuredClone(workflow);
  template.nodes.forEach((node) => delete node.credentials);
  fs.writeFileSync(templatePath, JSON.stringify(template));
  const result = spawnSync(process.execPath, [path.join(root, 'scripts/merge_n8n_workflow_credentials.js'), existingPath, templatePath, outputPath], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  const merged = JSON.parse(fs.readFileSync(outputPath, 'utf8'));
  const mergedNodes = Object.fromEntries(merged.nodes.map((node) => [node.name, node]));
  assert.deepEqual(mergedNodes['Calcular cotización determinista'].credentials.postgres, binding);
  assert.deepEqual(mergedNodes['Consultar catálogo para cotización determinista'].credentials.postgres, binding);
  assert.equal(mergedNodes['BoletoAI Agent'].credentials, undefined);
} finally {
  fs.rmSync(temp, { recursive: true, force: true });
}

process.stdout.write('workflow quote fallback tests passed\n');
