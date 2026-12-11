# 분석용 오프라인 합성 샘플

운영 데이터 없이 실제 분석 코어를 실행하는 샘플입니다. 모든 수치, 거래, 시설, 경계와 좌표는 가상입니다. 일부 지명과 시군 코드는 분석 입력 형식을 맞추기 위해 사용했습니다.

| 모델 ID | 입력 파일 | 실행 범위 | 기본 CSV | LLM용 CSV |
| --- | ---: | --- | ---: | ---: |
| `elderly_welfare` (복지취약) | 8 | 제공한 공간 캐시·인구 자료를 사용한 전처리 → 분석 | 4 | 미생성 |
| `settlement` (정주환경) | 2 | 전처리된 생활여건·시설 자료 → 분석 | 4 | 14 |
| `commercial` (상권활력) | 36 | 전처리된 점포·카드·인구 자료와 합성 T점수 기준 → 분석 | 5 | 18 |
| `population_risk` (인구소멸위험) | 6 | 전처리된 2020~2025년 인구·이동·시설 지표 → 분석 | 7 | 14 |

입력은 Parquet 50개와 JSON 2개입니다. 입력을 다시 생성할 필요는 없습니다. 이 샘플은 FILE ETL, 외부 API, PostgreSQL 없이 실행하며 DB 적재나 LLM 호출은 하지 않습니다. FILE ETL 연동 확인은 [별도 주민인구 예제](../../../analysis/DATASRC.md#주민인구-연결-예제)를 사용하세요.

## 실행

먼저 [분석 이미지 빌드 방법](../../../analysis/README.md#docker-빌드-및-확인)에 따라 `cb-analysis-runtime:local`을 빌드합니다. 그다음 이 README가 있는 `samples/analysis/offline/` 폴더에서 아래 명령을 실행합니다. 한 모델만 시연하려면 반복 목록에서 해당 ID만 남깁니다.

### Bash

```bash
(
  set -e
  sample="$(pwd)"
  stamp="$(date +%Y%m%d-%H%M%S)"
  for model in elderly_welfare settlement commercial population_risk; do
    out="$sample/outputs/$stamp/$model"
    mkdir -p "$out"
    if [ "$model" = elderly_welfare ]; then
      docker run --rm --pull=never --network none \
        --mount "type=bind,source=$sample/elderly_welfare,target=/sample,readonly" \
        --mount "type=bind,source=$out,target=/results" \
        cb-analysis-runtime:local --model "$model" --settings /sample/settings.json --skip-load
    else
      docker run --rm --pull=never --network none \
        --mount "type=bind,source=$sample,target=/samples,readonly" \
        --mount "type=bind,source=$out,target=/results" \
        --entrypoint python cb-analysis-runtime:local -B /samples/demo.py run "$model"
    fi
  done
)
```

### PowerShell

```powershell
$sample = (Get-Location).Path
$stamp = Get-Date -Format yyyyMMdd-HHmmss
foreach ($model in 'elderly_welfare', 'settlement', 'commercial', 'population_risk') {
    $out = Join-Path $sample "outputs/$stamp/$model"
    New-Item -ItemType Directory -Path $out -ErrorAction Stop | Out-Null
    if ($model -eq 'elderly_welfare') {
        $welfare = Join-Path $sample 'elderly_welfare'
        docker run --rm --pull=never --network none `
            --mount "type=bind,source=$welfare,target=/sample,readonly" `
            --mount "type=bind,source=$out,target=/results" `
            cb-analysis-runtime:local --model $model --settings /sample/settings.json --skip-load
    } else {
        docker run --rm --pull=never --network none `
            --mount "type=bind,source=$sample,target=/samples,readonly" `
            --mount "type=bind,source=$out,target=/results" `
            --entrypoint python cb-analysis-runtime:local -B /samples/demo.py run $model
    }
    if ($LASTEXITCODE -ne 0) { throw "Sample failed: $model" }
}
```

## 결과 확인

- `outputs/<실행시각>/<모델 ID>/base/`: 기본 결과 CSV
- `outputs/<실행시각>/<모델 ID>/llm/`: LLM용 CSV와 체크섬 목록. 복지취약 예제는 생성하지 않습니다.
- `outputs/<실행시각>/<모델 ID>/logs/csv_export.json`: 파일별 행 수 및 DB 적재 여부(`false`)
- 상권활력의 `mart/qa/qa_report_202512.txt`: 분석 내장 품질 검사

출력과 로그는 저장소에 포함하지 않습니다.
