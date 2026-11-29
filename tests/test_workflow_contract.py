import json
import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / "n8n" / "workflow.json"
PROMPT_PATH = ROOT / "n8n" / "prompts" / "agent_system.md"
CHECKOUT_PATH = ROOT / "n8n" / "checkout.json"


class WorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}

    def test_prompt_matches_exported_agent_system_message(self):
        self.assertEqual(
            self.nodes["BoletoAI Agent"]["parameters"]["options"]["systemMessage"].strip(),
            PROMPT_PATH.read_text(encoding="utf-8").strip(),
        )

    def test_webhook_contract_and_auth_validation_exist(self):
        webhook = self.nodes["Webhook BoletoAI"]
        self.assertEqual(webhook["parameters"]["httpMethod"], "POST")
        self.assertEqual(webhook["parameters"]["path"], "boletoai-agente")
        self.assertEqual(webhook["parameters"]["responseMode"], "responseNode")
        self.assertNotIn("authentication", webhook["parameters"])
        validator = self.nodes["Validar solicitud"]["parameters"]["jsCode"]
        self.assertNotRegex(validator, r"attestation|nonce|timestamp|N8N_WEBHOOK_SECRET")
        self.assertIn("RESERVATION_FLOW_NOT_READY", validator)

    def test_execution_template_never_receives_chat_attestation(self):
        self.assertNotIn("Autorizar sesión de chat", self.nodes)
        self.assertNotIn("¿Sesión autorizada?", self.nodes)
        self.assertNotRegex(json.dumps(self.workflow), r"attestation|chat_turn_nonces|BOLETOAI_CHAT_SIGNING_KEY|N8N_WEBHOOK_SECRET")
        self.assertEqual(self.nodes["Postgres Chat Memory"]["parameters"]["sessionKey"],
                         "={{ $('Validar contrato').first().json.session_id }}")
        settings = self.workflow["settings"]
        for setting in ("saveDataSuccessExecution", "saveDataErrorExecution"):
            self.assertEqual(settings[setting], "none")
        for setting in ("saveManualExecutions", "saveExecutionProgress"):
            self.assertIs(settings[setting], False)
        self.assertEqual(self.workflow["pinData"], {})

    def test_agent_has_model_memory_and_bounded_tools(self):
        self.assertIn("OpenRouter Chat Model", self.workflow["connections"])
        self.assertIn("Google Gemini Chat Model - Fallback", self.workflow["connections"])
        self.assertIn("Postgres Chat Memory", self.workflow["connections"])
        self.assertTrue(self.nodes["BoletoAI Agent"]["parameters"]["needsFallback"])
        for node_name in ("OpenRouter Chat Model", "Google Gemini Chat Model - Fallback"):
            self.assertEqual(
                self.workflow["connections"][node_name]["ai_languageModel"][0][0]["node"],
                "BoletoAI Agent",
            )
        self.assertEqual(self.nodes["OpenRouter Chat Model"]["parameters"]["model"], "nvidia/nemotron-3.5-super-vl:free")
        self.assertEqual(self.nodes["Google Gemini Chat Model - Fallback"]["parameters"]["modelName"], "models/gemini-2.5-flash")
        self.assertEqual(self.nodes["Google Gemini Chat Model - Fallback"]["type"], "@n8n/n8n-nodes-langchain.lmChatGoogleGemini")
        self.assertEqual(self.nodes["Postgres Chat Memory"]["parameters"]["contextWindowLength"], 10)

        catalog = self.nodes["consultar_catalogo_eventos"]["parameters"]
        quote = self.nodes["calcular_cotizacion_exacta"]["parameters"]
        self.assertIn("public.consultar_catalogo_eventos", catalog["query"])
        self.assertIn("public.calcular_cotizacion_exacta", quote["query"])
        self.assertRegex(catalog["query"], r"\$1.*\$7")
        self.assertRegex(quote["query"], r"\$1.*\$5")
        self.assertIn("$fromAI(", catalog["options"]["queryReplacement"])
        self.assertIn("$fromAI(", quote["options"]["queryReplacement"])
        self.assertIn("$('Validar contrato').first().json.session_id", quote["options"]["queryReplacement"])
        self.assertNotRegex(catalog["query"], r"(?i)\b(insert|update|delete|drop)\b")
        self.assertNotRegex(quote["query"], r"(?i)\b(insert|update|delete|drop)\b")
        self.assertEqual(self.workflow["connections"]["calcular_cotizacion_exacta"]["ai_tool"], [])
        self.assertEqual(self.nodes["Calcular cotización determinista"]["type"], "n8n-nodes-base.postgres")
        self.assertIn("public.calcular_cotizacion_exacta", self.nodes["Calcular cotización determinista"]["parameters"]["query"])

    def test_offline_deterministic_quote_fallback_and_credential_merge(self):
        result = subprocess.run(
            ["node", str(ROOT / "tests" / "test_workflow_quote_fallback.js")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("workflow quote fallback tests passed", result.stdout)

    def test_export_has_no_instance_credentials_and_is_inactive(self):
        self.assertFalse(self.workflow["active"])
        for node in self.workflow["nodes"]:
            self.assertNotIn("credentials", node)
            if node["type"] == "n8n-nodes-base.code":
                self.assertEqual(node["parameters"]["language"], "javaScript")
        serialized = json.dumps(self.workflow)
        self.assertNotRegex(serialized, r"sk-or-v1-[A-Za-z0-9]{12,}")
        self.assertNotIn("registrar_prereserva_confirmada", serialized)

    def test_demo_checkout_only_forwards_ciphertext_and_requires_simulation_acknowledgment(self):
        checkout = json.loads(CHECKOUT_PATH.read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in checkout["nodes"]}
        self.assertFalse(checkout["active"])
        code = nodes["Validar contrato de compra"]["parameters"]["jsCode"]
        self.assertIn("datos_personales_cifrados", code)
        self.assertIn("pago_demo_confirmado !== true", code)
        self.assertIn("hasPlaintextPersonalKey", code)
        self.assertEqual(checkout["connections"]["Webhook compra demo"]["main"][0][0]["node"],
                         "Validar contrato de compra")
        self.assertNotRegex(json.dumps(checkout), r"(?i)private[-_]key|cedula_hmac|BOLETOAI_CEDULA_HMAC_KEY")

    def test_workflow_connections_reach_agent_and_webhook_responses(self):
        connections = self.workflow["connections"]
        paths = {name: [[edge["node"] for edge in branch] for branch in con["main"]]
                 for name, con in connections.items() if "main" in con}
        self.assertEqual(paths["Webhook BoletoAI"], [["Validar solicitud"]])
        self.assertEqual(paths["Validar solicitud"], [["¿Es una consulta?"]])
        self.assertEqual(paths["¿Es una consulta?"], [["Validar contrato"], ["Preparar respuesta de error"]])
        self.assertEqual(paths["Validar contrato"], [["BoletoAI Agent"]])
        self.assertEqual([name for name, branches in paths.items() if any("BoletoAI Agent" in b for b in branches)],
                         ["Validar contrato"])
        self.assertIn("Responder webhook", json.dumps(connections["Formatear respuesta API"]))
        self.assertIn("Responder webhook", json.dumps(connections["Preparar respuesta de error"]))


if __name__ == "__main__":
    unittest.main()
