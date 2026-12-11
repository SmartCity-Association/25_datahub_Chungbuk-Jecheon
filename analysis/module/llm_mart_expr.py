"""Small, closed expression vocabulary for the delivered NL2SQL contracts.

This is not a SQL interpreter. Unsupported delivery expressions fail at contract
compilation, rather than falling back to eval(), floats, or a database query.
"""
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re


def compile_expr(sql):
    sql = sql.strip()
    if re.fullmatch(r"[ds]\.\w+", sql):
        return {'op': 'column', 'value': sql}
    if sql == 'NULL':
        return {'op': 'constant', 'value': None}
    if re.fullmatch(r"'(?:[^']|'')*'", sql):
        return {'op': 'constant', 'value': sql[1:-1].replace("''", "'")}
    if re.fullmatch(r'-?\d+', sql):
        return {'op': 'constant', 'value': int(sql)}
    if sql == 'COUNT(*)':
        return {'op': 'count'}
    # Preserve the delivered CAST(38,12), division increment=4, ROUND(...,6).
    if sql.startswith('ROUND((1-CAST(MAX('):
        pattern = (r'ROUND\(\(1-CAST\((MAX\(.+?\)) AS DECIMAL\(38,12\)\)'
                   r'/NULLIF\((MAX\(.+?\)),0\)\)\*100,6\)')
        match = re.fullmatch(pattern, sql)
        if match:
            return {'op': 'survival_percent', 'closed': compile_expr(match[1]),
                    'base': compile_expr(match[2]), 'cast_scale': 12,
                    'division_scale': 16, 'scale': 6}
    match = re.fullmatch(r'(MAX|SUM|CHAR_LENGTH|RIGHT)\((.*)\)', sql)
    if match:
        argument = match[2]
        node = {'op': match[1].lower()}
        if match[1] == 'RIGHT':
            argument, count = argument.rsplit(',', 1)
            node['count'] = int(count)
        node['arg'] = compile_expr(argument)
        return node
    match = re.fullmatch(r'CAST\((.+) AS UNSIGNED\)', sql)
    if match:
        return {'op': 'unsigned', 'arg': compile_expr(match[1])}
    if sql.startswith('CASE ') and sql.endswith(' END'):
        body = sql[5:-4]
        head, remainder = body.split('WHEN ', 1)
        selector = compile_expr(head.strip()) if head.strip() else None
        cases = []
        for part in re.split(r'\s+WHEN\s+', remainder):
            condition, value = part.split(' THEN ', 1)
            default = None
            if ' ELSE ' in value:
                value, default = value.split(' ELSE ', 1)
            if selector:
                condition = {'op': 'eq', 'left': selector, 'right': compile_expr(condition)}
            else:
                left, right = condition.split('=', 1)
                condition = {'op': 'eq', 'left': compile_expr(left), 'right': compile_expr(right)}
            cases.append({'when': condition, 'then': compile_expr(value)})
        return {'op': 'case', 'cases': cases,
                'else': compile_expr(default) if default is not None else compile_expr('NULL')}
    raise ValueError('Unsupported delivered expression: ' + sql)


def evaluate(node, row, group=None):
    op = node['op']
    if op == 'column':
        return row[node['value']]
    if op == 'constant':
        return node['value']
    if op == 'eq':
        left, right = evaluate(node['left'], row), evaluate(node['right'], row)
        return left is not None and right is not None and left == right
    if op == 'case':
        for case in node['cases']:
            if evaluate(case['when'], row):
                return evaluate(case['then'], row)
        return evaluate(node['else'], row)
    if op in ('max', 'sum'):
        values = [evaluate(node['arg'], item) for item in group]
        values = [value for value in values if value is not None]
        if not values:
            return None
        return max(values) if op == 'max' else sum(values, Decimal(0))
    if op == 'count':
        return len(group)
    if op == 'survival_percent':
        closed = evaluate(node['closed'], row, group)
        base = evaluate(node['base'], row, group)
        if closed is None or base in (None, 0):
            return None
        with localcontext() as context:
            context.prec = 96
            closed = Decimal(closed).quantize(Decimal(1).scaleb(-node['cast_scale']), rounding=ROUND_HALF_UP)
            ratio = (closed / base).quantize(Decimal(1).scaleb(-node['division_scale']), rounding=ROUND_HALF_UP)
            return ((1 - ratio) * 100).quantize(Decimal(1).scaleb(-node['scale']), rounding=ROUND_HALF_UP)
    value = evaluate(node['arg'], row)
    if value is None:
        return None
    if op == 'char_length':
        return len(value)
    if op == 'right':
        return value[-node['count']:]
    if op == 'unsigned':
        # All delivered year/time codes are integral; reject lossy SQL coercion.
        if not re.fullmatch(r'\d+', value) or int(value) >= 2 ** 64:
            raise ValueError('Invalid unsigned code: ' + value)
        return Decimal(value)
    raise ValueError('Unsupported contract operation: ' + op)


def expression_type(node, columns):
    op = node['op']
    if op == 'column':
        return columns[node['value']]['type']
    if op == 'constant':
        value = node['value']
        return None if value is None else 'BIGINT' if isinstance(value, int) else f'VARCHAR({max(1, len(value))})'
    if op == 'case':
        return union_type([expression_type(c['then'], columns) for c in node['cases']] +
                          [expression_type(node['else'], columns)])
    if op == 'max':
        return expression_type(node['arg'], columns)
    if op == 'sum':
        typ = expression_type(node['arg'], columns)
        match = re.fullmatch(r'(?:NUMERIC|DECIMAL)\((\d+),(\d+)\)', typ)
        return f'DECIMAL({min(65, int(match[1]) + 10)},{match[2]})' if match else 'DECIMAL(65,0)'
    if op == 'survival_percent':
        return 'DECIMAL(65,6)'
    if op == 'unsigned':
        return 'DECIMAL(20,0)'
    if op in ('count', 'char_length'):
        return 'BIGINT'
    if op == 'right':
        return f"VARCHAR({node['count']})"
    raise ValueError('Unsupported contract type: ' + op)


def union_type(types):
    types = [typ.replace('NUMERIC', 'DECIMAL') for typ in types if typ is not None]
    if not types:
        raise ValueError('Cannot infer an all-NULL column')
    if len(set(types)) == 1:
        return types[0]
    strings = [re.fullmatch(r'(?:VAR)?CHAR\((\d+)\)', typ) for typ in types]
    if all(strings):
        return f'VARCHAR({max(int(match[1]) for match in strings)})'
    raise ValueError('Incompatible UNION types: ' + str(types))
