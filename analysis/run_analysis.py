"""Select a model, receive inputs, preprocess, analyze and save its marts."""
import argparse
import json
from pathlib import Path

from module import pipeline, hub_sources


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description='상권활력·정주환경·인구소멸위험·제천 POI·복지 취약 분석')
    parser.add_argument('--model', choices=tuple(pipeline.STAGES), help='실행할 분석')
    parser.add_argument('--settings', type=Path, help='미지정 시 config/<model>.json 사용')
    parser.add_argument('--mode', choices=('all', 'receive', 'preprocess', 'analysis', 'llm', 'load'), default='all')
    parser.add_argument('--load-db', action='store_true', help='결과 CSV 생성 후 기본·LLM DM을 DB에 적재')
    parser.add_argument('--skip-load', action='store_true', help='설정과 관계없이 DB 적재 생략')
    parser.add_argument('--check-settings', action='store_true', help='설정만 확인하고 종료')
    parser.add_argument('--plan', action='store_true', help='실행할 처리 순서만 확인')
    parser.add_argument('--list', action='store_true', help='선택 가능한 분석 목록')
    parser.add_argument('--received-version', help='수신 완료 버전 지정. all/preprocess에서 사용; 기본은 최근 완료 버전')
    parser.add_argument('--shared-cache-report', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--development-source', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    parser.add_argument('--input-version', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not args.list and not args.model:
        parser.error('--model을 지정해 주세요.')
    if args.skip_load and args.load_db:
        parser.error('--skip-load와 --load-db를 함께 지정할 수 없습니다.')
    if args.received_version and args.mode not in ('all', 'preprocess'):
        parser.error('--received-version은 all/preprocess에서 사용합니다.')
    if args.shared_cache_report and (args.mode != 'all' or args.model not in pipeline.WELFARE_SHARED or args.worker):
        parser.error('--shared-cache-report는 공유 캐시를 생성하는 모델의 전체 실행에서만 사용합니다.')
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.list:
        print('\n'.join(pipeline.STAGES))
        return 0

    cfg = pipeline.load_config(args.model, args.settings, False)
    if args.model == 'elderly_welfare' and args.mode == 'llm':
        raise ValueError('복지 취약 분석은 기본 DM 4종만 정의되어 있습니다.')
    if args.check_settings:
        print(json.dumps(pipeline.describe(cfg), ensure_ascii=False, indent=2))
        return 0
    if args.worker:
        preprocessing, analysis = pipeline.STAGES[args.model]
        if args.worker not in (*preprocessing, analysis):
            raise ValueError('해당 분석에 속하지 않는 단계입니다.')
        hub_sources.bind_paths(cfg, version=args.input_version)
        pipeline.worker(cfg, args.worker, args.development_source)
        return 0

    do_load = pipeline.database_requested(cfg, args.mode, args.load_db, args.skip_load)
    if args.plan:
        print(json.dumps(pipeline.execution_plan(cfg, args.mode, do_load), ensure_ascii=False, indent=2))
        return 0

    if args.mode in ('analysis', 'llm', 'load'):
        hub_sources.bind_paths(cfg)
    pipeline.validate_run(cfg, args.mode, do_load, args.development_source)

    if args.mode == 'receive':
        pipeline.receive_data(cfg)
        return 0

    # 1. 수신 완료 버전을 고정하고 분석 입력으로 정규화합니다. API를 호출하지 않습니다.
    if args.mode in ('all', 'preprocess'):
        pipeline.prepare_received_data(cfg, args.received_version)

    # 2. 생활인구 및 분석별 입력 전처리
    if args.mode in ('all', 'preprocess'):
        pipeline.preprocess_data(cfg, args.development_source)

    # 3. 담당자가 작성한 기존 분석 실행
    if args.mode in ('all', 'analysis'):
        pipeline.analyze_data(cfg, args.development_source)

    # 4. 기본 DM 검증, LLM DM 생성 및 선택적 DB 적재
    if args.mode in ('llm', 'load'):
        pipeline.check_completed_analysis(cfg)
    if args.mode in ('all', 'analysis', 'llm', 'load'):
        pipeline.save_results(cfg, do_load)
    if args.shared_cache_report:
        hub_sources.atomic_json(args.shared_cache_report, pipeline.welfare_shared_cache(cfg))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
