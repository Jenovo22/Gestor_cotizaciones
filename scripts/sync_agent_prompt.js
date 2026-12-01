#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const workflowPath = path.join(root, 'n8n/workflow.json');
const promptPath = path.join(root, 'n8n/prompts/agent_system.md');
const workflow = JSON.parse(fs.readFileSync(workflowPath, 'utf8'));
const agent = workflow.nodes.find((node) => node.name === 'BoletoAI Agent');
const responseFormatter = workflow.nodes.find((node) => node.name === 'Formatear respuesta API');
const prepareDelivery = workflow.nodes.find((node) => node.name === 'Preparar envío PDF');
const attachDelivery = workflow.nodes.find((node) => node.name === 'Adjuntar resultado de envío PDF');

if (!agent?.parameters?.options) throw new Error('BoletoAI Agent options are missing');
if (!responseFormatter?.parameters?.jsCode) throw new Error('Response formatter is missing');
if (!prepareDelivery?.parameters || !attachDelivery?.parameters) throw new Error('PDF delivery flow nodes are missing');
agent.parameters.options.systemMessage = fs.readFileSync(promptPath, 'utf8').trim();
const oldToolNames = "['consultar_catalogo_eventos','calcular_cotizacion_exacta','preparar_entrega_cotizacion','estado_entrega_cotizacion']";
const interimToolNames = "['consultar_catalogo_eventos','calcular_cotizacion_exacta','enviar_cotizacion_telegram']";
const currentToolNames = "['consultar_catalogo_eventos','calcular_cotizacion_exacta','validar_envio_cotizacion_pdf']";
if (responseFormatter.parameters.jsCode.includes(oldToolNames)) {
  responseFormatter.parameters.jsCode = responseFormatter.parameters.jsCode.replace(oldToolNames, currentToolNames);
} else if (responseFormatter.parameters.jsCode.includes(interimToolNames)) {
  responseFormatter.parameters.jsCode = responseFormatter.parameters.jsCode.replace(interimToolNames, currentToolNames);
} else if (!responseFormatter.parameters.jsCode.includes(currentToolNames)) {
  throw new Error('Legacy tool allowlist was not found in the response formatter');
}
prepareDelivery.parameters.jsCode = `const agent=$('BoletoAI Agent').first().json;
const steps=Array.isArray(agent.intermediateSteps)?agent.intermediateSteps:[];
const parse=value=>{if(typeof value==='string'){try{return parse(JSON.parse(value))}catch{return null}}if(Array.isArray(value))return value.length?parse(value[0]):null;if(value&&typeof value==='object'){if(Array.isArray(value.rows))return parse(value.rows);if(Array.isArray(value.data))return parse(value.data);return value}return null};
const step=steps.filter(s=>String(s.action?.tool??s.action?.toolName??s.tool??'')==='validar_envio_cotizacion_pdf').at(-1);
const row=step?parse(step.observation):null;
const sessionId=$('Validar contrato').first().json.session_id;
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
const valid=row&&uuid(row.cotizacion_id)&&row.session_id===sessionId&&row.confirmacion_explicita===true&&typeof row.nombre_completo==='string'&&row.nombre_completo.length>=3&&row.nombre_completo.length<=120;
const delivery_request=valid?{accion:'enviar_cotizacion_telegram',session_id:sessionId,cotizacion_id:row.cotizacion_id,nombre_completo:row.nombre_completo,confirmacion_explicita:true}:null;
return [{json:{should_send:Boolean(delivery_request),delivery_request}}];`;
attachDelivery.parameters.jsCode = `const prepared=$('Formatear respuesta API').first().json;
const raw=$input.first().json;
const body=raw&&typeof raw.body==='object'&&raw.body!==null?raw.body:raw;
const response={...(prepared.response_body||{})};
const allowed=new Set(['SENDING','SENT','FAILED','UNCERTAIN']);
let state=allowed.has(body?.estado)?body.estado:null;
let message=typeof body?.mensaje==='string'?body.mensaje:null;
if(!state&&raw?.error){state=Number(raw.statusCode)>=400&&Number(raw.statusCode)<500?'FAILED':'UNCERTAIN';message=state==='FAILED'?'Checkout rechazó el envío del PDF.':'No se pudo confirmar el resultado; verifica el chat antes de reintentar.';}
if(state){
  const result={estado:state};
  if(Number.isInteger(body.telegram_message_id)&&body.telegram_message_id>0)result.telegram_message_id=body.telegram_message_id;
  if(message&&message.length<=240)result.mensaje=message;
  response.resultado_envio_cotizacion=result;
  const used=Array.isArray(response.herramientas_usadas)?response.herramientas_usadas.filter(x=>typeof x==='string'):[];
  response.herramientas_usadas=[...new Set([...used,'enviar_cotizacion_telegram'])];
  response.respuesta=state==='SENT'&&result.telegram_message_id
    ?'Telegram confirmó el envío del PDF de demostración.'
    :message||'No se pudo confirmar el envío del PDF de demostración.';
}
return [{json:{http_status:prepared.http_status,response_body:response}}];`;

workflow.nodes = workflow.nodes.filter((node) => !['Pasar respuesta API', 'Adjuntar resultado de entrega'].includes(node.name));
delete workflow.connections['Pasar respuesta API'];
delete workflow.connections['Adjuntar resultado de entrega'];
workflow.connections['BoletoAI Agent'].main = [[{node:'Preparar envío PDF',type:'main',index:0}]];
workflow.connections['Preparar envío PDF'] = {main:[[ {node:'Formatear respuesta API',type:'main',index:0} ]]};
workflow.connections['Formatear respuesta API'] = {main:[[ {node:'¿Enviar PDF de cotización?',type:'main',index:0} ]]};
workflow.connections['¿Enviar PDF de cotización?'] = {main:[[{node:'Enviar PDF por Telegram',type:'main',index:0}],[{node:'Responder webhook',type:'main',index:0}]]};
workflow.connections['Enviar PDF por Telegram'] = {main:[[ {node:'Adjuntar resultado de envío PDF',type:'main',index:0} ]]};
workflow.connections['Adjuntar resultado de envío PDF'] = {main:[[ {node:'Responder webhook',type:'main',index:0} ]]};
fs.writeFileSync(workflowPath, `${JSON.stringify(workflow, null, 2)}\n`);
