"""Shared living-population preprocessing entry point; no DB connections."""
import argparse
import json
from pathlib import Path

from module.living_population_io import load_core, load_settings, plan, process


def main(argv=None):
    parser = argparse.ArgumentParser(description='생활인구 CSV/ZIP/Parquet 입력의 공통 전처리')
    parser.add_argument('--settings', type=Path, default=Path(__file__).resolve().parent / 'config/living_population.json', help='입출력 경로·처리 기간 JSON')
    parser.add_argument('--check-inputs', action='store_true', help='기간별 원본 존재 확인. DB 접속·압축 해제·결과 생성 없음')
    parser.add_argument('--development-source', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    config = load_settings(args.settings)
    _, check = plan(config)
    if args.check_inputs:
        print(json.dumps(check, ensure_ascii=False, indent=2))
        return 0 if check['found_months'] and (not check['missing_months'] or check['allow_partial']) else 2
    if check['missing_months'] and not check['allow_partial']:
        raise ValueError('설정 기간의 원본이 부족합니다. --check-inputs로 확인해 주세요: ' + ', '.join(check['missing_months']))
    core = load_core(args.development_source)
    result = process(config, core)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
