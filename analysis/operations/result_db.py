"""Inspect or explicitly load completed analysis marts without rerunning analysis."""

import argparse
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys

import sqlalchemy as sa
from sqlalchemy.dialects import mysql, postgresql
from sqlalchemy.schema import CreateTable, SetColumnComment, SetTableComment


MODELS = ("commercial", "settlement", "population_risk", "jecheon_poi", "elderly_welfare")
MYSQL = "mariadb"
PG = "postgresql"


def settings(args):
    app = args.app.resolve()
    sys.path.insert(0, str(app))
    from module import llm_mart

    path = args.settings or app / "config" / (args.model + ".json")
    if args.model == 'elderly_welfare':
        from module import elderly_welfare
        cfg = elderly_welfare.load_settings(path, bind_inputs=False)
    else:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if cfg.get("model", args.model) != args.model:
        raise ValueError("Selected model differs from settings")
    cfg.update(model=args.model, _settings_file=str(path.resolve()))
    if args.results:
        root = args.results.resolve()
        cfg["paths"].update(standardized_directory=str(root / "base"), llm_directory=str(root / "llm"))
        cfg.setdefault("output", {})["llm_directory"] = str(root / "llm")
    return llm_mart, llm_mart.resolved_config(cfg)


def column_type(spec):
    if spec in ("SMALLINT", "INTEGER", "BIGINT"):
        return {"SMALLINT": sa.SmallInteger, "INTEGER": sa.Integer, "BIGINT": sa.BigInteger}[spec]()
    match = re.fullmatch(r"(CHAR|VARCHAR|NUMERIC|DECIMAL)\((\d+)(?:,\s*(\d+))?\)", spec)
    if not match:
        raise ValueError("Unsupported contract type: " + spec)
    kind, size, scale = match.groups()
    if kind in ("NUMERIC", "DECIMAL") and scale is not None:
        return sa.Numeric(int(size), int(scale))
    if kind in ("CHAR", "VARCHAR") and scale is None:
        return (sa.CHAR if kind == "CHAR" else sa.VARCHAR)(int(size))
    raise ValueError("Invalid contract type: " + spec)


def tables(plan, backend, schema):
    meta = sa.MetaData(schema=schema)
    options = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"} if backend == MYSQL else {}
    return [
        sa.Table(
            entry["name"], meta,
            *(sa.Column(col["name"], column_type(col["type"].upper()),
                        nullable=col["nullable"], autoincrement=False, comment=col.get("comment") or col.get("description") or None)
              for col in entry["columns"]),
            sa.PrimaryKeyConstraint(*entry["pk"]),
            comment=entry.get("comment") or entry.get("logical") or entry.get("title") or None, **options,
        )
        for entry in (*plan["base_tables"], *plan["tables"])
    ]


def ddl(definitions, backend):
    dialect = mysql.dialect(paramstyle="named") if backend == MYSQL else postgresql.dialect(paramstyle="named")
    parts = ["-- Review with the DBA. No DROP, TRUNCATE, or automatic schema creation."]
    for table in definitions:
        parts.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        if backend == PG:
            if table.comment:
                parts.append(str(SetTableComment(table).compile(dialect=dialect)) + ";")
            parts.extend(str(SetColumnComment(col).compile(dialect=dialect)) + ";" for col in table.c if col.comment)
    return "\n\n".join(parts) + "\n"


def compatible(actual, expected):
    if isinstance(expected, sa.Numeric):
        return isinstance(actual, sa.Numeric) and (actual.precision, actual.scale) == (expected.precision, expected.scale)
    if isinstance(expected, sa.Integer):
        if isinstance(expected, (sa.BigInteger, sa.SmallInteger)):
            return isinstance(actual, type(expected))
        return isinstance(actual, sa.Integer) and not isinstance(actual, (sa.BigInteger, sa.SmallInteger))
    return isinstance(actual, type(expected)) and actual.length == expected.length


def inspect_tables(conn, definitions, backend, schema):
    if not definitions:
        return []
    inspector = sa.inspect(conn)
    physical = set(inspector.get_table_names(schema=schema))
    report = []
    for table in definitions:
        entry = {"table": table.name, "issues": []}
        issues = entry["issues"]
        if table.name not in physical:
            issues.append("Physical table is missing, not visible, or a view")
        else:
            columns = inspector.get_columns(table.name, schema=schema)
            generated = [col for col in columns if col.get("computed") is not None]
            entry["generated_columns"] = [col["name"] for col in generated]
            if any(col["name"] in table.c for col in generated):
                issues.append("Generated columns must not be insert targets")
            columns = [col for col in columns if col.get("computed") is None]
            if [col["name"] for col in columns] != list(table.c.keys()):
                issues.append("Column names/order differ")
            else:
                for actual, expected in zip(columns, table.c, strict=True):
                    if not compatible(actual["type"], expected.type) or bool(actual["nullable"]) != expected.nullable:
                        issues.append("Type/nullability differs: " + expected.name)
            if inspector.get_pk_constraint(table.name, schema=schema)["constrained_columns"] != [c.name for c in table.primary_key]:
                issues.append("Primary key differs")
            if backend == MYSQL:
                storage = conn.execute(sa.text(
                    "SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:name"
                ), {"name": table.name}).scalar()
                if (storage or "").upper() != "INNODB":
                    issues.append("InnoDB is required")
        report.append(entry)
    return report


def engine_for(args):
    driver = "mysql+pymysql" if args.backend == MYSQL else "postgresql+psycopg2"
    port = args.port or (3306 if args.backend == MYSQL else 5432)
    if "MART_DB_PASSWORD" in os.environ:
        password = os.environ["MART_DB_PASSWORD"]
    else:
        if not sys.stdin.isatty():
            raise ValueError("A terminal is needed for the password prompt")
        password = getpass("DB password: ")
    query = {"charset": "utf8mb4"} if args.backend == MYSQL else {"sslmode": args.sslmode}
    if args.ca_file:
        query["ssl_ca" if args.backend == MYSQL else "sslrootcert"] = str(args.ca_file)
        if args.backend == MYSQL:
            query.update(ssl_verify_cert="true", ssl_verify_identity="true")
    url = sa.URL.create(driver, args.user, password, args.host, port, args.database, query)
    return sa.create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)


def identity(conn, args):
    sql = "SELECT VERSION(), DATABASE()" if args.backend == MYSQL else "SELECT VERSION(), current_database()"
    version, database = conn.exec_driver_sql(sql).one()
    if database != args.database:
        raise ValueError("Connected database is not the requested database")
    if args.backend == MYSQL and not re.match(r"11\.8\.\d+.*MariaDB", version):
        raise ValueError("Expected MariaDB 11.8, received: " + version)
    if args.backend == PG and not version.startswith("PostgreSQL "):
        raise ValueError("Expected PostgreSQL, received: " + version)
    return {"backend": args.backend, "server_version": version, "database": database}


def write_grants(conn, table):
    qualified = conn.dialect.identifier_preparer.format_table(table)
    return dict(conn.execute(sa.text(
        "SELECT has_schema_privilege(:schema, 'USAGE') AS usage, "
        "has_table_privilege(:name, 'INSERT') AS insert, "
        "has_table_privilege(:name, 'DELETE') AS delete"
    ), {'name': qualified, 'schema': table.schema}).mappings().one())


def create_candidates(conn, definitions, schema):
    grant = conn.execute(sa.text(
        "SELECT has_schema_privilege(oid, 'USAGE') AS can_use, has_schema_privilege(oid, 'CREATE') AS can_create "
        "FROM pg_catalog.pg_namespace WHERE nspname = :schema"
    ), {'schema': schema}).mappings().one_or_none()
    if grant is None:
        raise ValueError('Target schema must already exist: ' + schema)
    if not grant['can_use']:
        raise ValueError('Missing USAGE on target schema: ' + schema)
    if any(table.schema != schema for table in definitions):
        raise ValueError('Result table contract is outside the target schema')
    query = sa.text(
        "SELECT c.relname, c.relkind FROM pg_catalog.pg_class c "
        "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = :schema AND c.relname IN :names"
    ).bindparams(sa.bindparam('names', expanding=True))
    kinds = dict(conn.execute(query, {'schema': schema, 'names': [table.name for table in definitions]}).all())
    conflicts = [table.name for table in definitions if kinds.get(table.name) not in (None, 'r', 'p')]
    if conflicts:
        raise ValueError('Existing target object is not a result table: ' + ', '.join(conflicts))
    missing = [table for table in definitions if table.name not in kinds]
    if missing and not grant['can_create']:
        raise ValueError('Missing CREATE on target schema: ' + schema)
    return missing


def check(engine, args, definitions):
    with engine.connect() as conn:
        conn.exec_driver_sql("START TRANSACTION READ ONLY" if args.backend == MYSQL else "SET TRANSACTION READ ONLY")
        info = identity(conn, args)
        info.update(operation="read_only_check", schema=args.schema)
        if args.connect_only:
            return info, True
        planned = ({table.name for table in create_candidates(conn, definitions, args.schema)}
                   if args.create_missing_tables else set())
        existing = {entry['table']: entry for entry in inspect_tables(
            conn, [table for table in definitions if table.name not in planned], args.backend, args.schema)}
        report = [existing[table.name] if table.name in existing
                  else {'table': table.name, 'issues': [], 'would_create': True}
                  for table in definitions]
        for table, entry in zip(definitions, report, strict=True):
            if entry["issues"] or entry.get('would_create'):
                continue
            try:
                with conn.begin_nested():
                    conn.execute(sa.select(table).limit(0)).close()
                entry["select"] = True
            except sa.exc.DBAPIError:
                entry["select"] = False
                entry["issues"].append("Column SELECT failed")
            if args.backend == PG:
                entry['write_grants'] = write_grants(conn, table)
                if args.check_write and not all(entry['write_grants'].values()):
                    entry['issues'].append('Missing schema USAGE or table INSERT/DELETE')
            else:
                entry["write_grants"] = "not tested; ask DBA to verify INSERT/DELETE"
        info["tables"] = report
        return info, not any(item["issues"] for item in report)


def load_policies(definitions, snapshots, plan, mode, automatic):
    policies = {}
    declared = {entry['name']: entry.get('period_column') for entry in (*plan['base_tables'], *plan['tables'])}
    for table in definitions:
        rows = snapshots[table.name]
        original_period = declared[table.name] or next((k for k in ('crt_ym', 'crtr_ym') if k in table.c), None)
        if automatic and (not rows or mode == 'append'):
            raise ValueError('Automatic loads require non-empty replacement results: ' + table.name)
        if mode == 'replace_period' or (automatic and original_period):
            if not original_period or original_period not in table.c or any(row[original_period] is None for row in rows):
                raise ValueError('Missing replacement period: ' + table.name)
            values = sorted({row[original_period] for row in rows})
            if automatic and any(not re.fullmatch(r'[0-9]{4}(?:0[1-9]|1[0-2])', str(value)) for value in values):
                raise ValueError('Invalid automatic replacement period: ' + table.name)
            policies[table.name] = ('replace_period', table.c[original_period].in_(values), values)
        else:
            policies[table.name] = (mode, None, [])
    return policies


def load(engine, args, definitions, cfg, llm, plan):
    if args.settings:
        status_file = args.settings.resolve().parent / 'status.json'
        if args.automatic and not status_file.is_file():
            raise ValueError('Automatic load requires a verified operations run')
        if status_file.is_file():
            status = json.loads(status_file.read_text(encoding='utf-8'))
            ready = json.loads(status_file.with_name('results_ready.json').read_text(encoding='utf-8'))
            valid_stage = (status['status'] == 'complete'
                           or status['status'] == 'running' and status['stage'] == 'database')
            if (not valid_stage or args.results.resolve() != status_file.parent / 'results'
                    or status['model'] != cfg['model'] or ready['model'] != cfg['model']
                    or ready['received_version'] != status.get('received_version')
                    or ready['settings_sha256'] != llm.digest(args.settings)):
                raise ValueError('The operations run has no verified result for this input')
    if cfg['model'] == 'elderly_welfare':
        from module import elderly_welfare, mart_load

        elderly_welfare.completed_results(cfg)
        snapshots = {table['name']: mart_load.records(cfg, table) for table in plan['base_tables']}
    else:
        base, _ = llm.source_records(cfg, plan)
        snapshots = base | {table["name"]: rows for table, rows in llm.prepared_snapshot(cfg)}
    mode = cfg["load"]["mode"]
    if mode not in ("replace_snapshot", "replace_period", "append"):
        raise ValueError("Unknown load mode")
    size = cfg["load"]["batch_size"]
    if type(size) is not int or size < 1:
        raise ValueError("Invalid batch size")
    policies = load_policies(definitions, snapshots, plan, mode, args.automatic)
    with engine.begin() as conn:
        report = identity(conn, args)
        if args.create_missing_tables:
            conn.execute(sa.text('SELECT pg_advisory_xact_lock(hashtextextended(:target, 0))'),
                         {'target': f'cb_analysis_table_creation:{args.schema}'}).close()
        if args.automatic and args.backend == PG:
            conn.execute(sa.text('SELECT pg_advisory_xact_lock(hashtextextended(:target, 0))'),
                         {'target': f"cb_analysis:{args.schema}:{cfg['model']}"}).close()
        missing = create_candidates(conn, definitions, args.schema) if args.create_missing_tables else []
        created = [table.name for table in missing]
        created_set = set(created)
        existing = [table for table in definitions if table.name not in created_set]
        schemas = inspect_tables(conn, existing, args.backend, args.schema)
        if any(item["issues"] for item in schemas):
            raise ValueError("Destination schema differs; run check before loading: "
                             + ', '.join(item['table'] for item in schemas if item['issues']))
        if args.automatic and args.backend == PG:
            for table in existing:
                if not all(write_grants(conn, table).values()):
                    raise ValueError('Missing schema USAGE or table INSERT/DELETE: ' + table.name)
        for table in missing:
            table.create(conn, checkfirst=False)
        if missing and any(item['issues'] for item in inspect_tables(conn, missing, args.backend, args.schema)):
            raise ValueError('Newly created table does not match the result contract')
        if args.backend == MYSQL:
            conn.exec_driver_sql("SET SESSION sql_mode='STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'")
        loaded = []
        for table in definitions:
            rows = snapshots[table.name]
            policy, condition, periods = policies[table.name]
            count = sa.select(sa.func.count()).select_from(table)
            before = conn.execute(count).scalar_one()
            removed = 0
            if policy == "replace_snapshot":
                removed = before
                conn.execute(table.delete())
            elif policy == "replace_period":
                removed = conn.execute(count.where(condition)).scalar_one()
                conn.execute(table.delete().where(condition))
            for start in range(0, len(rows), size):
                conn.execute(table.insert(), rows[start:start + size]).close()
                if args.backend == MYSQL and conn.exec_driver_sql("SHOW WARNINGS").fetchall():
                    raise ValueError("MariaDB raised an insert warning: " + table.name)
            after = conn.execute(count).scalar_one()
            if after != before - removed + len(rows):
                raise ValueError("Destination row count differs: " + table.name)
            loaded.append({'table': table.name, 'mode': policy, 'periods': periods,
                           'loaded_rows': len(rows), 'total_rows': after})
    return dict(report, operation="committed_load", mode=mode, created_tables=created, tables=loaded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("check", "ddl", "load"))
    parser.add_argument("--backend", required=True, choices=(MYSQL, PG))
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--app", type=Path, default=Path.cwd())
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--results", type=Path, help="Model result directory with base/ and llm/")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--database")
    parser.add_argument("--user")
    parser.add_argument("--schema", help="PostgreSQL target schema, default public")
    parser.add_argument("--sslmode", default="prefer", choices=("disable", "require", "prefer", "verify-ca", "verify-full"))
    parser.add_argument("--ca-file", type=Path)
    parser.add_argument("--connect-only", action="store_true")
    parser.add_argument('--check-write', action='store_true')
    parser.add_argument('--automatic', action='store_true')
    parser.add_argument('--create-missing-tables', action='store_true',
                        help='Plan or create absent PostgreSQL result tables in an existing target schema')
    parser.add_argument("--apply", action="store_true", help="Explicitly authorize load to change rows")
    args = parser.parse_args()
    if args.operation != "ddl" and not all((args.host, args.database, args.user)):
        parser.error("check/load require --host, --database and --user")
    if args.operation == "load" and (not args.apply or not args.results):
        parser.error("load changes data and requires both --apply and --results")
    if args.apply and args.operation != "load":
        parser.error("--apply is only for load")
    if args.connect_only and args.operation != "check":
        parser.error("--connect-only is only for check")
    if args.check_write and (args.operation != 'check' or args.connect_only):
        parser.error('--check-write requires a model check')
    if args.create_missing_tables and (args.backend != PG or args.operation == 'ddl'
                                       or args.connect_only or not args.schema):
        parser.error('--create-missing-tables requires PostgreSQL check/load and an explicit target schema')
    if args.automatic and (args.operation != 'load' or not args.settings):
        parser.error('--automatic requires a verified operations run')
    if not args.connect_only and not args.model:
        parser.error("--model is required unless using check --connect-only")
    if args.backend == MYSQL and args.schema:
        parser.error("For MariaDB, choose the database with --database, not --schema")
    if args.backend == PG:
        args.schema = args.schema or "public"
    try:
        if args.connect_only:
            definitions = []
        else:
            llm, cfg = settings(args)
            if args.model == 'elderly_welfare':
                from module import mart_load

                plan = {'base_tables': mart_load.tables(cfg), 'tables': []}
            else:
                plan, _ = llm.contract(cfg)
            definitions = tables(plan, args.backend, args.schema)
        if args.operation == "ddl":
            sys.stdout.write(ddl(definitions, args.backend))
            return 0
        engine = engine_for(args)
        try:
            result, ok = (check(engine, args, definitions) if args.operation == "check"
                          else (load(engine, args, definitions, cfg, llm, plan), True))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if ok else 2
        finally:
            engine.dispose()
    except (ValueError, OSError, KeyError, sa.exc.SQLAlchemyError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
