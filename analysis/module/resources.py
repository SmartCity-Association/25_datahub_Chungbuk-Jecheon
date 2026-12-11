"""Resource-aware subprocess execution; never accept partial results as completed."""
import json
import math
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def settings():
    path = Path(os.environ.get('ANALYSIS_RESOURCE_CONFIG', ROOT / 'config/runtime_resources.json'))
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    for name in ('system_reserve_mb', 'poll_seconds', 'thread_count', 'code_chunk_rows',
                 'query_memory_mb', 'query_temp_limit_mb', 'parquet_batch_rows'):
        if isinstance(value[name], bool) or not isinstance(value[name], (int, float)) or not math.isfinite(value[name]) or value[name] <= 0:
            raise ValueError('runtime_resources.json: invalid ' + name)
    for name in ('thread_count', 'code_chunk_rows', 'query_memory_mb', 'query_temp_limit_mb', 'parquet_batch_rows'):
        if int(value[name]) != value[name]:
            raise ValueError('runtime_resources.json: ' + name + ' must be an integer')
        value[name] = int(value[name])
    fraction = value['memory_fraction']
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0 < fraction < 1:
        raise ValueError('memory_fraction must be between zero and one')
    limit = value['memory_limit_mb']
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit <= 0):
        raise ValueError('memory_limit_mb must be null or a positive number')
    return value


def cgroup_memory():
    """Read this process's Linux cgroup, including nested v2 and common v1 mounts."""
    try:
        memberships = Path('/proc/self/cgroup').read_text().splitlines()
    except OSError:
        return None
    for row in memberships:
        _, controllers, relative = row.split(':', 2)
        if not controllers:
            roots = [Path('/sys/fs/cgroup') / relative.lstrip('/'), Path('/sys/fs/cgroup')]
            names = ('memory.max', 'memory.current')
        elif 'memory' in controllers.split(','):
            roots = [Path('/sys/fs/cgroup/memory') / relative.lstrip('/'), Path('/sys/fs/cgroup/memory')]
            names = ('memory.limit_in_bytes', 'memory.usage_in_bytes')
        else:
            continue
        for root in roots:
            try:
                maximum = int((root / names[0]).read_text().strip())
                current = int((root / names[1]).read_text().strip())
                if 0 < maximum < 2 ** 60:
                    return maximum, current
            except (OSError, ValueError):
                continue
    return None


def budget(options, memory, group=None):
    total, available = memory.total, memory.available
    if group:
        total, available = min(total, group[0]), min(available, max(0, group[0] - group[1]))
    reserve = options['system_reserve_mb'] * 1024 ** 2
    limit = min(total * options['memory_fraction'], available - reserve)
    if options['memory_limit_mb'] is not None:
        limit = min(limit, options['memory_limit_mb'] * 1024 ** 2)
    if limit <= 0:
        raise MemoryError('분석 시작 전 가용 메모리가 운영 예약분보다 부족합니다.')
    return int(limit)


def terminate_tree(process):
    import psutil
    try:
        children = psutil.Process(process.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    for child in reversed(children):
        try:
            child.terminate()
        except psutil.NoSuchProcess:
            pass
    if process.poll() is None:
        process.terminate()
    _, alive = psutil.wait_procs(children, timeout=5)
    for child in alive:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def configure_worker():
    import pyarrow as pa
    count = settings()['thread_count']
    pa.set_cpu_count(count)
    pa.set_io_thread_count(count)


def run(command, stream, report):
    import psutil
    options = settings()
    env = {**os.environ, 'PYTHONUNBUFFERED': '1'}
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS',
                 'ARROW_NUM_THREADS', 'NUMBA_NUM_THREADS', 'LOKY_MAX_CPU_COUNT'):
        env[name] = str(options['thread_count'])
    record = {'status': 'running', 'memory_limit_mb': None,
              'peak_rss_mb': 0, 'thread_count': options['thread_count'], 'poll_seconds': options['poll_seconds']}
    started = time.monotonic()
    process = None
    try:
        limit = budget(options, psutil.virtual_memory(), cgroup_memory())
        record['memory_limit_mb'] = round(limit / 1024 ** 2, 1)
        stream.write(json.dumps({'resource_budget': record}, ensure_ascii=False) + '\n')
        stream.flush()
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, env=env)
        parent = psutil.Process(process.pid)
        while process.poll() is None:
            try:
                family = [parent, *parent.children(recursive=True)]
                rss = 0
                for member in family:
                    try:
                        rss += member.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                record['peak_rss_mb'] = max(record['peak_rss_mb'], round(rss / 1024 ** 2, 1))
                if rss > limit:
                    record['status'] = 'memory_limit_exceeded'
                    raise MemoryError('분석 메모리 상한 초과: ' + str(record['peak_rss_mb']) + ' MB / ' + str(record['memory_limit_mb']) + ' MB')
                group = cgroup_memory()
                if group and group[0] - group[1] < options['system_reserve_mb'] * 1024 ** 2:
                    record['status'] = 'container_memory_low'
                    raise MemoryError('컨테이너 잔여 메모리가 예약분보다 부족하여 분석을 중단합니다.')
            except psutil.NoSuchProcess:
                break
            time.sleep(options['poll_seconds'])
        returncode = process.wait()
        record.update(status='success' if returncode == 0 else 'failed', returncode=returncode)
        return subprocess.CompletedProcess(command, returncode)
    except BaseException as exc:
        if process is not None:
            terminate_tree(process)
        if record['status'] == 'running':
            record['status'] = 'failed'
        record['error'] = str(exc)
        stream.write(json.dumps({'resource_failure': record}, ensure_ascii=False) + '\n')
        stream.flush()
        raise
    finally:
        record['seconds'] = round(time.monotonic() - started, 2)
        Path(report).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
