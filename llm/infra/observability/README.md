# 서비스 지표와 로그

운영자는 Grafana에서 충북도·제천시 서비스의 지표와 컨테이너 로그를 조회합니다. Prometheus는 서비스와 수집기가 노출한 지표를 주기적으로 읽습니다. Alloy는 컨테이너 로그에 서비스·프로젝트 정보를 붙여 Loki로 전송합니다.

```mermaid
flowchart LR
    metrics["API·워커·인프라의 지표"] --> prom[("Prometheus")]
    logs["컨테이너 로그"] --> alloy["Alloy"]
    alloy --> loki[("Loki")]
    prom --> grafana["Grafana 대시보드와 탐색 화면"]
    loki --> grafana
```

[Prometheus 수집 설정](prometheus/prometheus.yml) · [로그 수집 설정](alloy/config.alloy) · [Grafana 대시보드](grafana/dashboards/) · [서비스 구성](../../docker-compose.observability.yml)
