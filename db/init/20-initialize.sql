\set ON_ERROR_STOP on
\getenv etl_user ETL_DB_USER
\getenv etl_password ETL_DB_PASSWORD
\getenv analysis_user ANALYSIS_DB_USER
\getenv analysis_password ANALYSIS_DB_PASSWORD
\getenv portal_user PORTAL_DB_USER
\getenv portal_password PORTAL_DB_PASSWORD

BEGIN;
CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public;
CREATE ROLE :"etl_user" LOGIN PASSWORD :'etl_password';
CREATE ROLE :"analysis_user" LOGIN PASSWORD :'analysis_password';
CREATE ROLE :"portal_user" LOGIN PASSWORD :'portal_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO :"etl_user";
CREATE SCHEMA datasrc AUTHORIZATION :"etl_user";
CREATE SCHEMA datamart AUTHORIZATION :"analysis_user";
GRANT USAGE ON SCHEMA datasrc TO :"analysis_user";
GRANT USAGE ON SCHEMA datamart TO :"portal_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"etl_user" IN SCHEMA datasrc
    GRANT SELECT ON TABLES TO :"analysis_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"analysis_user" IN SCHEMA datamart
    GRANT SELECT ON TABLES TO :"portal_user";
ALTER ROLE :"analysis_user" SET search_path TO datamart, datasrc, public;
ALTER ROLE :"portal_user" SET search_path TO datamart, public;
COMMIT;
