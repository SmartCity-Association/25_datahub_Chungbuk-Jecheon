\getenv app_password APP_DB_PASSWORD
\getenv catalog_password CATALOG_DB_PASSWORD

CREATE ROLE llm_app LOGIN PASSWORD :'app_password';
CREATE ROLE llm_catalog LOGIN PASSWORD :'catalog_password';
ALTER ROLE llm_catalog SET default_transaction_read_only = on;
GRANT CONNECT, CREATE ON DATABASE llm_metadata TO llm_app;
GRANT USAGE, CREATE ON SCHEMA public TO llm_app;
