"""Remove reusable chat attestations from the n8n execution input template."""

import json
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / "n8n" / "workflow.json"


def main():
    workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
    nodes = {node["name"]: node for node in workflow["nodes"]}

    webhook = nodes["Webhook BoletoAI"]
    webhook["parameters"].pop("authentication", None)
    webhook.pop("credentials", None)

    validator = nodes["Validar solicitud"]["parameters"]
    validator["jsCode"] = """const body = $input.first().json.body;

function reject(status, code, message) {
  return [{json:{route:'error',http_status:status,response_body:{status:'error',session_id:null,respuesta:message,herramientas_usadas:[],propuesta_reserva:null,reserva_confirmada:null,evidencia_grounding:null,error:{codigo:code,mensaje:message,reintentable:false}}}}];
}
if (!body || typeof body !== 'object' || Array.isArray(body)) return reject(400,'INVALID_REQUEST','El cuerpo debe ser un objeto JSON.');
if (body.accion === 'confirmar_prereserva') return reject(409,'RESERVATION_FLOW_NOT_READY','La confirmación todavía no está habilitada.');
if (body.accion !== 'chat') return reject(400,'INVALID_ACTION','La acción solicitada no está permitida.');
const isUuid = value => typeof value === 'string' && value.length === 36 && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
if (!isUuid(body.session_id)) return reject(400,'INVALID_SESSION','La sesión no es válida.');
if (typeof body.mensaje !== 'string' || !body.mensaje.trim() || body.mensaje.length > 4000) return reject(400,'INVALID_MESSAGE','El mensaje debe tener entre 1 y 4000 caracteres.');
return [{json:{route:'chat',session_id:body.session_id,mensaje:body.mensaje.trim()}}];"""

    nodes["Validar contrato"]["parameters"]["jsCode"] = (
        "const item=$input.first().json; "
        "if (item.route !== 'chat') throw new Error('Invalid internal chat route'); "
        "return [{json:{session_id:item.session_id,mensaje:item.mensaje}}];"
    )
    workflow["nodes"] = [
        node for node in workflow["nodes"]
        if node["name"] not in {"Autorizar sesión de chat", "¿Sesión autorizada?"}
    ]

    if_node = workflow["connections"]["¿Es una consulta?"]["main"]
    if_node[0] = [{"node": "Validar contrato", "type": "main", "index": 0}]
    workflow["connections"].pop("Autorizar sesión de chat", None)
    workflow["connections"].pop("¿Sesión autorizada?", None)
    workflow["connections"]["Validar contrato"] = {
        "main": [[{"node": "BoletoAI Agent", "type": "main", "index": 0}]]
    }
    workflow["active"] = False
    WORKFLOW.write_text(json.dumps(workflow, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
