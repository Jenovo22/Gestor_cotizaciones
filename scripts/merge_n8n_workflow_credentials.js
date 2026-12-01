const fs = require('node:fs');

const [existingPath, templatePath, checkoutPath, credentialId, outputPath] = process.argv.slice(2);
if (!existingPath || !templatePath || !checkoutPath || !credentialId || !outputPath) {
  throw new Error('Usage: merge_n8n_workflow_credentials.js existing.json template.json checkout.json credential-id output.json');
}

const existingDocument = JSON.parse(fs.readFileSync(existingPath, 'utf8'));
const template = JSON.parse(fs.readFileSync(templatePath, 'utf8'));
const checkoutDocument = JSON.parse(fs.readFileSync(checkoutPath, 'utf8'));
const existing = Array.isArray(existingDocument)
  ? existingDocument.find((workflow) => workflow.id === template.id)
  : existingDocument;
if (!existing?.nodes || !template?.nodes) throw new Error('Workflow export/template is missing its nodes array');
const existingNodes = new Map(existing.nodes.map((node) => [node.name, node]));
const credentialSourceNames = new Map([
  ['Google Gemini Chat Model', ['Google Gemini Chat Model - Fallback']],
  ['Google Gemini Chat Model - Fallback', ['Google Gemini Chat Model']],
  ['OpenRouter Chat Model', ['OpenRouter Chat Model - Fallback']],
  ['OpenRouter Chat Model - Fallback', ['OpenRouter Chat Model']],
]);
const checkout = Array.isArray(checkoutDocument)
  ? checkoutDocument.filter((workflow) => workflow.id === 'BoletoAIDemoCheckout')
  : [checkoutDocument];
if (checkout.length !== 1 || checkout[0]?.id !== 'BoletoAIDemoCheckout' ||
    checkout[0]?.name !== 'BoletoAI - Compra demo' || !Array.isArray(checkout[0]?.nodes)) {
  throw new Error('Expected exactly the stable BoletoAI demo checkout workflow');
}
const checkoutNodes = checkout[0].nodes.filter((node) =>
  ['Webhook compra demo', 'Servicio de compra'].includes(node.name));
if (checkoutNodes.length !== 2 || checkoutNodes.some((node) =>
  node.type !== 'n8n-nodes-base.webhook' && node.type !== 'n8n-nodes-base.httpRequest')) {
  throw new Error('Expected exactly the two protected checkout credential nodes');
}
const bindings = checkoutNodes.map((node) => node.credentials?.httpHeaderAuth);
if (bindings.some((binding) => !binding || binding.name !== 'BoletoAI Webhook Header' ||
  typeof binding.id !== 'string' || !binding.id)) {
  throw new Error('Missing or mismatched BoletoAI Webhook Header credential on checkout workflow');
}
if (new Set(bindings.map((binding) => binding.id)).size !== 1) {
  throw new Error('Checkout nodes do not share one BoletoAI Webhook Header credential');
}
const headerCredential = bindings[0];
if (headerCredential.id !== credentialId) {
  throw new Error('Checkout workflow credential does not match the uniquely resolved credential');
}

for (const node of template.nodes) {
  if (node.name === 'Webhook BoletoAI') {
    delete node.credentials;
    continue;
  }
  const oldNode = existingNodes.get(node.name) ||
    (credentialSourceNames.get(node.name) || []).map((name) => existingNodes.get(name)).find(Boolean);
  if (oldNode?.type === node.type && oldNode.credentials) {
    const preserved = { ...oldNode.credentials };
    delete preserved.httpHeaderAuth;
    if (Object.keys(preserved).length) node.credentials = preserved;
    else delete node.credentials;
  } else {
    delete node.credentials;
  }
}

const validationTool = template.nodes.find((node) => node.name === 'validar_envio_cotizacion_pdf');
const quotePostgresCredential = existingNodes.get('calcular_cotizacion_exacta')?.credentials?.postgres;
if (!validationTool || validationTool.type !== 'n8n-nodes-base.postgresTool' ||
    !quotePostgresCredential || quotePostgresCredential.name !== 'BoletoAI PostgreSQL Tools' ||
    typeof quotePostgresCredential.id !== 'string' || !quotePostgresCredential.id) {
  throw new Error('Missing constrained validation tool or existing PostgreSQL Tools credential');
}
validationTool.credentials = { postgres: quotePostgresCredential };

const sender = template.nodes.find((node) => node.name === 'Enviar PDF por Telegram');
if (!sender || sender.type !== 'n8n-nodes-base.httpRequest') {
  throw new Error('Missing deterministic Telegram PDF sender node');
}
sender.credentials = { httpHeaderAuth: headerCredential };

fs.writeFileSync(outputPath, JSON.stringify(template), { mode: 0o600 });
