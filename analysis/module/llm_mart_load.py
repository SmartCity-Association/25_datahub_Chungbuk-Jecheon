"""Explicit, transactional snapshot loading; never creates or connects an engine."""
from decimal import Decimal
import re

import sqlalchemy as sa

from . import mart_load


def load_snapshots(cfg, engine, snapshots, *, mode=None):
    """Load (table contract, validated records) pairs in a single transaction.

    DDL is intentionally external to the transaction (MariaDB implicitly commits
    DDL). All schemas are checked before the first DELETE or INSERT.
    """
    settings = cfg.get('load', {})
    mode = mode or settings.get('mode', 'replace_snapshot')
    if mode not in ('replace_snapshot', 'replace_period', 'append'):
        raise ValueError('Unsupported mart load mode: ' + str(mode))
    size = settings.get('batch_size', 500)
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError('load.batch_size must be a positive integer')
    snapshots = list(snapshots)
    names = [table['name'] for table, _ in snapshots]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate destination tables')
    periods = {}
    for table, rows in snapshots:
        if not rows:
            raise ValueError('Empty snapshots are not loaded: ' + table['name'])
        if mode == 'replace_period':
            configured = table.get('period_column')
            candidates = ([configured] if configured in rows[0] else
                          [c for c in ('crt_ym', 'crtr_ym') if c in rows[0]])
            if not candidates:
                raise ValueError('No period column for replace_period: ' + table['name'])
            key = candidates[0]
            values = {row[key] for row in rows}
            if None in values:
                raise ValueError('NULL replacement period: ' + table['name'])
            periods[table['name']] = (key, sorted(values))
    report = []
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect not in ('mysql', 'mariadb', 'postgresql', 'sqlite'):
            raise ValueError('Only PostgreSQL, MariaDB 11.8 and isolated SQLite tests are supported')
        if dialect in ('mysql', 'mariadb'):
            version = conn.execute(sa.text('SELECT VERSION()')).scalar_one()
            if not re.match(r'11\.8\.\d+.*MariaDB', version):
                raise ValueError('Expected MariaDB 11.8, received: ' + version)
            conn.execute(sa.text("SET SESSION sql_mode='STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'"))
        inspector = sa.inspect(conn)
        schema = settings.get('schema') or ('public' if dialect == 'postgresql' else None)
        if schema and dialect in ('mysql', 'mariadb'):
            raise ValueError('MariaDB uses the database in the connection URL, not load.schema')
        physical = set(inspector.get_table_names(schema=schema))
        if not set(names) <= physical:
            raise ValueError('Destination must be existing physical tables, not views: ' + str(set(names) - physical))
        mart_load.validate_schema(conn, [table for table, _ in snapshots], schema=schema)
        if dialect in ('mysql', 'mariadb'):
            for name in names:
                storage = conn.execute(sa.text('SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:n'), {'n': name}).scalar_one()
                if storage.upper() != 'INNODB':
                    raise ValueError('InnoDB is required: ' + name)
        quote = conn.dialect.identifier_preparer.quote
        for table, rows in snapshots:
            name = ((quote(schema) + '.') if schema else '') + quote(table['name'])
            before = conn.execute(sa.text(f'SELECT COUNT(*) FROM {name}')).scalar_one()
            deleted = 0
            if mode == 'replace_snapshot':
                conn.execute(sa.text(f'DELETE FROM {name}'))
                deleted = before
            elif mode == 'replace_period':
                key, values = periods[table['name']]
                clause = sa.text(f'SELECT COUNT(*) FROM {name} WHERE {quote(key)} IN :periods').bindparams(sa.bindparam('periods', expanding=True))
                deleted = conn.execute(clause, {'periods': values}).scalar_one()
                statement = sa.text(f'DELETE FROM {name} WHERE {quote(key)} IN :periods').bindparams(sa.bindparam('periods', expanding=True))
                conn.execute(statement, {'periods': values})
            columns = ','.join(quote(c['name']) for c in table['columns'])
            parameters = ','.join(':' + c['name'] for c in table['columns'])
            statement = sa.text(f'INSERT INTO {name} ({columns}) VALUES ({parameters})')
            for start in range(0, len(rows), size):
                batch = rows[start:start + size]
                if dialect == 'sqlite':
                    batch = [{k: str(v) if isinstance(v, Decimal) else v for k, v in row.items()} for row in batch]
                conn.execute(statement, batch).close()
                if dialect in ('mysql', 'mariadb') and conn.exec_driver_sql('SHOW WARNINGS').fetchall():
                    raise ValueError('MariaDB load warning: ' + table['name'])
            count = conn.execute(sa.text(f'SELECT COUNT(*) FROM {name}')).scalar_one()
            if count != before - deleted + len(rows):
                raise ValueError('Loaded row count differs: ' + table['name'])
            report.append({'table': table['name'], 'rows': len(rows), 'total_rows': count})
    return report
