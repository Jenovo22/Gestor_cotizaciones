\getenv tools_login_password BOLETOAI_AGENT_DB_PASSWORD

BEGIN;

CREATE ROLE boletoai_tools_login LOGIN PASSWORD :'tools_login_password';
GRANT boletoai_tools TO boletoai_tools_login;
GRANT CONNECT ON DATABASE boletoai TO boletoai_tools_login;

INSERT INTO schema_migrations (version, description)
VALUES ('004', 'Dedicated login for restricted n8n catalog and quote tools');

COMMIT;
