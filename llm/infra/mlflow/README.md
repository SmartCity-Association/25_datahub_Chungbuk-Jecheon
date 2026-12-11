# MLflow 모델 레지스트리

운영자는 모델 관리 화면에서 등록된 버전과 배포 상태를 확인합니다. MLflow는 모델·버전 정보를 PostgreSQL에 저장하고, 등록 스크립트가 작성한 모델 경로 참조 파일을 별도 아티팩트 저장소에 보관합니다. 가중치는 모델 서버의 경로에서 읽습니다.

```mermaid
flowchart TB
    register["모델 버전 등록 스크립트"] --> server["MLflow 서버"]
    ui["운영자 모델 관리 화면"] --> server
    server --> db[("PostgreSQL · 모델 및 버전 정보")]
    server --> artifacts[("아티팩트 저장소 · 모델 경로 참조 파일")]
```

등록한 언어 모델 버전을 서버에 적용하는 절차는 모델 운영 문서에 있습니다. [모델 등록·배포](../../scripts/modelops/README.md) · [MLflow 서비스 구성](../../docker-compose.mlflow.yml)
