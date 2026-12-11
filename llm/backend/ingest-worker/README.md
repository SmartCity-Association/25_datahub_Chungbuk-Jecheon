# 문서 적재 워커 (Ingest Worker)

적재 워커는 테넌트의 적재 큐에서 작업을 받아 문서 검색 색인과 자연어 질의용 데이터셋을 만듭니다. 관리자가 등록한 PDF·DOCX는 문서 검색 대상으로, CSV·XLSX는 PostgreSQL에서 조회할 정형 데이터로 적재합니다.

## 적재 흐름

```mermaid
flowchart TB
    queue["테넌트 적재 큐"] -->|PDF·DOCX| parse["본문·표 파싱"]
    parse --> clean["본문 정제 · 개인정보 마스킹 · 메타데이터 태깅"]
    clean --> chunks["청크 생성"]
    chunks -->|벡터 생성·저장| vector[("Qdrant")]
    chunks -->|문서·청크 정보 저장| db[("테넌트 PostgreSQL")]
    clean -->|원본 보관 또는 기존 객체 연결| obj[("RustFS")]
    queue -->|CSV·XLSX| dataset["정형 데이터 검증"]
    dataset -->|원본 보관| obj
    dataset -->|테이블 적재·데이터셋 등록| db
```

PDF는 OCR을 끈 Docling으로 먼저 파싱합니다. Docling 변환에 실패하면 Kordoc으로 다시 파싱합니다. 표는 표 구조를 보존하도록 분할하고, 일반 본문은 KURE 임베딩으로 의미 경계를 찾아 청크를 구성합니다. [PDF 파서](app/parsers/pdf_parser.py) · [청크 생성](app/chunking/__init__.py)

문서 미리보기는 추출 결과를 확인하는 경로입니다. 원본 보관과 검색 색인 저장은 문서 적재 작업에서 수행합니다. [문서 적재·미리보기 작업](app/tasks/ingest.py) · [문서 파이프라인](app/pipeline.py) · [정형 데이터 파이프라인](app/nl2sql/pipeline.py)
