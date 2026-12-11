"""Check the mounted resource policy before creating or updating a container."""
import json
import sys


def validate(options, container_mb):
    if type(container_mb) is not int or container_mb < 4096:
        raise ValueError('CONTAINER_MEMORY_MB must be an integer of at least 4096 MiB')
    cap = options['memory_limit_mb']
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not 0 < cap <= container_mb:
        raise ValueError('Set a positive analysis memory_limit_mb below the container limit')
    if cap > container_mb * options['memory_fraction']:
        raise ValueError('Analysis cap exceeds container memory_fraction; lower the cap or raise the container limit')
    if cap + options['system_reserve_mb'] > container_mb:
        raise ValueError('Container limit cannot accommodate analysis cap and reserve')
    return {'container_memory_mb': container_mb, 'analysis_memory_limit_mb': cap,
            'system_reserve_mb': options['system_reserve_mb'], 'swap_enabled': False}


if __name__ == '__main__':
    from module import resources
    print(json.dumps(validate(resources.settings(), int(sys.argv[1])), ensure_ascii=False))
