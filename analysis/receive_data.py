"""Receive data separately from preprocessing, analysis and result loading."""
import argparse
import json
from pathlib import Path
import sys

from module import input_store, pipeline


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['api']:
        from module import api_collection
        return api_collection.main(argv[1:])
    parser = argparse.ArgumentParser(description='분석 입력 파일 수신 및 완료 버전 관리. 분석·결과 DB 적재는 실행하지 않습니다.')
    parser.add_argument('--model', choices=tuple(pipeline.STAGES), required=True)
    parser.add_argument('--settings', help='미지정 시 모델별 기본 JSON')
    parser.add_argument('--datasrc', type=Path, help='PostgreSQL datasrc 매핑 JSON')
    parser.add_argument('--check-datasrc', action='store_true', help='연결과 매핑만 읽기 전용으로 점검')
    parser.add_argument('--dataset', action='append', help='갱신할 데이터 식별자. 생략 시 전체 확인; 다른 자료는 기존 완료 자료 유지')
    parser.add_argument('--offline', action='store_true', help='API 호출 없이 기존 완료 자료 또는 내장 초기 자료 사용')
    parser.add_argument('--list-versions', action='store_true', help='수신 완료 버전 목록')
    parser.add_argument('--show-version', help='완료 버전의 파일·데이터 목록 확인')
    parser.epilog = '데이터허브 API 실행: python receive_data.py api --help'
    args = parser.parse_args(argv)
    cfg = pipeline.load_config(args.model, args.settings, False)
    if args.datasrc:
        cfg.setdefault('input', {})['datasrc'] = str(args.datasrc.resolve())
    if args.check_datasrc:
        if args.offline or args.list_versions or args.show_version:
            parser.error('--check-datasrc cannot be combined with offline or version inspection')
        result = input_store.check_datasrc(cfg, datasets=args.dataset)
    elif args.list_versions:
        result = input_store.versions(cfg)
    elif args.show_version:
        result = input_store.load(cfg, args.show_version)
    else:
        result = input_store.receive(cfg, datasets=args.dataset, offline=args.offline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
