const fs = require('node:fs');

const [existingPath, templatePath, outputPath] = process.argv.slice(2);
if (!existingPath || !templatePath || !outputPath) {
  throw new Error('Usage: merge_n8n_workflow_credentials.js existing.json template.json output.json');
}

const existingDocument = JSON.parse(fs.readFileSync(existingPath, 'utf8'));
const template = JSON.parse(fs.readFileSync(templatePath, 'utf8'));
const existing = Array.isArray(existingDocument)
  ? existingDocument.find((workflow) => workflow.id === template.id)
  : existingDocument;
if (!existing?.nodes || !template?.nodes) throw new Error('Workflow export/template is missing its nodes array');
const existingNodes = new Map(existing.nodes.map((node) => [node.name, node]));

for (const node of template.nodes) {
  if (node.name === 'Webhook BoletoAI') {
    delete node.credentials;
    continue;
  }
  const oldNode = existingNodes.get(node.name);
  if (oldNode?.type === node.type && oldNode.credentials) {
    node.credentials = oldNode.credentials;
  } else {
    delete node.credentials;
  }
}

fs.writeFileSync(outputPath, JSON.stringify(template), { mode: 0o600 });
