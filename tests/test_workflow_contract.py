import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / "n8n" / "workflow.json"
PROMPT_PATH = ROOT / "n8n" / "prompts" / "agent_system.md"
CHECKOUT_PATH = ROOT / "n8n" / "checkout.json"
CHECKOUT_MERGE = ROOT / "scripts" / "merge_checkout_workflow.js"
CHECKOUT_CREDENTIAL = ROOT / "scripts" / "resolve_checkout_credential.js"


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

    def test_purchase_chat_says_scope_inactive_and_agent_has_no_purchase_tool(self):
        prompt = PROMPT_PATH.read_text(encoding="utf-8")
        self.assertIn("esas funciones no están activas", prompt)
        self.assertIn("cotizaciones son datos sintéticos", prompt)
        self.assertIn("ya inicié", prompt)
        self.assertNotIn("canal oficial", prompt.lower())
        tool_names = {
            name for name, connections in self.workflow["connections"].items()
            if any(edge["node"] == "BoletoAI Agent"
                   for branch in connections.get("ai_tool", []) for edge in branch)
        }
        self.assertFalse(tool_names & {"Registrar compra", "Confirmar pago", "Reservar boletas"})
        self.assertEqual(tool_names, {"consultar_catalogo_eventos", "calcular_cotizacion_exacta",
                                      "preparar_entrega_cotizacion", "estado_entrega_cotizacion"})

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
        self.assertEqual(self.workflow["connections"]["calcular_cotizacion_exacta"]["ai_tool"][0][0]["node"], "BoletoAI Agent")

    def test_offline_agent_quote_orchestration_and_credential_merge(self):
        result = subprocess.run(
            ["node", str(ROOT / "tests" / "test_workflow_agent_orchestration.js")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("workflow Agent quote orchestration tests passed", result.stdout)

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
        self.assertIn("preparar_entrega_cotizacion", code)
        self.assertIn("estado_entrega_cotizacion", code)
        self.assertNotIn("'preparar'", code)
        self.assertNotIn("'confirmar'", code)
        self.assertEqual(checkout["connections"]["Webhook compra demo"]["main"][0][0]["node"],
                         "Validar contrato de compra")
        self.assertNotRegex(json.dumps(checkout), r"(?i)private[-_]key|cedula_hmac|BOLETOAI_CEDULA_HMAC_KEY")

    def test_quote_delivery_actions_are_closed_and_not_agent_tools(self):
        checkout = json.loads(CHECKOUT_PATH.read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in checkout["nodes"]}
        validator = nodes["Validar contrato de compra"]["parameters"]["jsCode"]
        self.assertIn("preparar_entrega_cotizacion", validator)
        self.assertIn("estado_entrega_cotizacion", validator)
        self.assertIn("Object.keys(body).some", validator)
        self.assertIn("Object.keys(body).some", validator)
        self.assertNotIn("sendMessage", json.dumps(self.workflow["connections"]))
        self.assertIn("preparar_entrega_cotizacion", json.dumps(self.workflow["connections"]))
        self.assertIn("estado_entrega_cotizacion", json.dumps(self.workflow["connections"]))
        self.assertNotRegex(json.dumps(checkout), r"(?i)(telegram[_-]?bot[_-]?token|123:[A-Za-z0-9_-]+)")

    def test_checkout_update_merge_preserves_only_required_credential_bindings_offline(self):
        template = json.loads(CHECKOUT_PATH.read_text(encoding="utf-8"))
        serialized_template = json.dumps(template)
        self.assertNotIn("credentials", serialized_template)
        self.assertNotRegex(serialized_template, r"(?i)(secret|token|private[-_]key)")
        existing = json.loads(json.dumps(template))
        existing["nodes"][0]["credentials"] = {
            "httpHeaderAuth": {"id": "synthetic-credential-id", "name": "BoletoAI Webhook Header"}
        }
        existing["nodes"][2]["credentials"] = {
            "httpHeaderAuth": {"id": "synthetic-credential-id", "name": "BoletoAI Webhook Header"}
        }
        existing["nodes"][1]["credentials"] = {"unrelated": {"id": "must-not-copy", "name": "Other"}}
        # Synthetic exports keep this regression fully offline; it never accesses n8n or PostgreSQL.
        with tempfile.TemporaryDirectory() as directory:
            existing_path = Path(directory) / "existing.json"
            existing_path.write_text(json.dumps(existing), encoding="utf-8")
            result = subprocess.run(
                ["node", str(CHECKOUT_MERGE), "update", "synthetic-credential-id",
                 "BoletoAI Webhook Header", str(existing_path)],
                input=serialized_template, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        merged = json.loads(result.stdout)
        nodes = {node["name"]: node for node in merged["nodes"]}
        self.assertEqual(nodes["Webhook compra demo"]["credentials"]["httpHeaderAuth"]["id"], "synthetic-credential-id")
        self.assertEqual(nodes["Servicio de compra"]["credentials"]["httpHeaderAuth"]["id"], "synthetic-credential-id")
        self.assertNotIn("credentials", nodes["Validar contrato de compra"])
        self.assertNotIn("must-not-copy", result.stdout)

        with tempfile.TemporaryDirectory() as directory:
            existing_path = Path(directory) / "existing-array.json"
            existing_path.write_text(json.dumps([existing]), encoding="utf-8")
            array_export = subprocess.run(
                ["node", str(CHECKOUT_MERGE), "update", "synthetic-credential-id",
                 "BoletoAI Webhook Header", str(existing_path)],
                input=serialized_template, capture_output=True, text=True, check=False,
            )
            conflicting_path = Path(directory) / "conflicting-array.json"
            conflicting_path.write_text(json.dumps([existing, dict(existing, id="different-synthetic-id")]),
                                        encoding="utf-8")
            conflicting_export = subprocess.run(
                ["node", str(CHECKOUT_MERGE), "update", "synthetic-credential-id",
                 "BoletoAI Webhook Header", str(conflicting_path)],
                input=serialized_template, capture_output=True, text=True, check=False,
            )
        self.assertEqual(array_export.returncode, 0, array_export.stderr)
        self.assertEqual(json.loads(array_export.stdout)["id"], "BoletoAIDemoCheckout")
        self.assertNotEqual(conflicting_export.returncode, 0)
        self.assertIn("exactly the stable checkout ID", conflicting_export.stderr)

        install = subprocess.run(
            ["node", str(CHECKOUT_MERGE), "install", "synthetic-credential-id",
             "BoletoAI Webhook Header"],
            input=serialized_template, capture_output=True, text=True, check=False,
        )
        self.assertEqual(install.returncode, 0, install.stderr)
        installed_nodes = {node["name"]: node for node in json.loads(install.stdout)["nodes"]}
        self.assertEqual(installed_nodes["Webhook compra demo"]["credentials"]["httpHeaderAuth"]["id"],
                         "synthetic-credential-id")
        self.assertEqual(installed_nodes["Servicio de compra"]["credentials"]["httpHeaderAuth"]["id"],
                         "synthetic-credential-id")
        self.assertNotIn("credentials", installed_nodes["Validar contrato de compra"])

        conflicting = dict(existing, id="different-workflow-id")
        with tempfile.TemporaryDirectory() as directory:
            existing_path = Path(directory) / "conflict.json"
            existing_path.write_text(json.dumps(conflicting), encoding="utf-8")
            refused = subprocess.run(
                ["node", str(CHECKOUT_MERGE), "update", "synthetic-credential-id",
                 "BoletoAI Webhook Header", str(existing_path)],
                input=serialized_template, capture_output=True, text=True, check=False,
            )
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("exactly the stable checkout ID", refused.stderr)

        existing["nodes"][0]["credentials"]["httpHeaderAuth"]["id"] = "stale-synthetic-id"
        with tempfile.TemporaryDirectory() as directory:
            existing_path = Path(directory) / "stale-credential.json"
            existing_path.write_text(json.dumps(existing), encoding="utf-8")
            refused = subprocess.run(
                ["node", str(CHECKOUT_MERGE), "update", "synthetic-credential-id",
                 "BoletoAI Webhook Header", str(existing_path)],
                input=serialized_template, capture_output=True, text=True, check=False,
            )
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("does not match the resolved credential", refused.stderr)

    def test_checkout_credential_lookup_requires_exactly_one_row_offline(self):
        for rows, expected in (([], False), (["only-synthetic-id"], True),
                               (["synthetic-id-a", "synthetic-id-b"], False)):
            with self.subTest(row_count=len(rows)):
                result = subprocess.run(
                    ["node", str(CHECKOUT_CREDENTIAL)], input=json.dumps(rows),
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode == 0, expected)
                if expected:
                    self.assertEqual(result.stdout, "only-synthetic-id")
                else:
                    self.assertEqual(result.stdout, "")
                    self.assertIn("exactly one", result.stderr)

    def test_checkout_publisher_refuses_stable_id_with_wrong_name_before_n8n(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            docker_stub = temp / "docker"
            calls_path = temp / "docker-calls.txt"
            forbidden_path = temp / "n8n-command-reached"
            docker_stub.write_text(
                "#!/usr/bin/env bash\n"
                "printf '%s\\n' \"$*\" >> \"$DOCKER_CALLS\"\n"
                "if [[ ${4:-} == n8n || ( ${2:-} == restart && ${3:-} == n8n ) ]]; then\n"
                "  : > \"$N8N_REACHED\"\n"
                "  exit 99\n"
                "fi\n"
                "if [[ $* == *credentials_entity* ]]; then\n"
                "  printf '%s\\n' '[\"synthetic-credential-id\"]'\n"
                "elif [[ $* == *workflow_entity* ]]; then\n"
                "  printf '%s\\t%s\\n' 'BoletoAIDemoCheckout' 'Unexpected synthetic workflow name'\n"
                "else\n"
                "  exit 98\n"
                "fi\n",
                encoding="utf-8",
            )
            docker_stub.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{temp}:{env['PATH']}"
            env["DOCKER_CALLS"] = str(calls_path)
            env["N8N_REACHED"] = str(forbidden_path)
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "publish_checkout.sh"), "--update"],
                cwd=ROOT, env=env, capture_output=True, text=True, check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("stable checkout ID with unexpected workflow name", result.stderr)
            self.assertFalse(forbidden_path.exists())
            calls = calls_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(calls), 2)
            self.assertTrue(all("postgres" in call for call in calls))

    def test_checkout_export_capture_discards_cli_status_and_returns_file_json(self):
        export_payload = json.dumps({"id": "BoletoAIDemoCheckout", "nodes": []})
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            docker_stub = temp / "docker"
            n8n_stub = temp / "n8n"
            docker_stub.write_text(
                "#!/usr/bin/env bash\n"
                "[[ \"$1 $2 $4\" == 'compose exec n8n' ]] || exit 97\n"
                "shift 4\n"
                "exec \"$@\"\n",
                encoding="utf-8",
            )
            n8n_stub.write_text(
                "#!/usr/bin/env bash\n"
                "[[ $1 == export:workflow ]] || exit 96\n"
                "for argument in \"$@\"; do [[ $argument == --output=* ]] && output=${argument#--output=}; done\n"
                "[[ -n ${output:-} ]] || exit 95\n"
                "printf '%s' \"$EXPORT_PAYLOAD\" > \"$output\"\n"
                "printf '%s\\n' 'Export complete: 1 workflow'\n"
                "printf '%s\\n' 'Export status on stderr' >&2\n",
                encoding="utf-8",
            )
            docker_stub.chmod(0o755)
            n8n_stub.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{temp}:{env['PATH']}"
            env["EXPORT_PAYLOAD"] = export_payload
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "capture_checkout_export.sh"), "BoletoAIDemoCheckout"],
                cwd=ROOT, env=env, capture_output=True, text=True, check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), json.loads(export_payload))
        self.assertNotIn("Export complete", result.stdout)
        self.assertEqual(result.stderr, "")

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
        self.assertEqual(connections["Formatear respuesta API"]["main"][0][0]["node"],
                         "Adjuntar resultado de entrega")
        self.assertIn("Responder webhook", json.dumps(connections["Adjuntar resultado de entrega"]))
        self.assertIn("Responder webhook", json.dumps(connections["Preparar respuesta de error"]))


if __name__ == "__main__":
    unittest.main()
