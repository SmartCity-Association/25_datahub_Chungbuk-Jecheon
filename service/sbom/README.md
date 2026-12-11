# 소프트웨어 구성요소 목록

소스 배포 기준 CycloneDX JSON이다. 웹은 npm 잠금 파일에 있는 빌드 의존성과 플랫폼별 선택 패키지까지 기록한다.

- [maven-runtime.cdx.json](maven-runtime.cdx.json) — Java 서버의 Maven 런타임 의존성
- [npm-assistant.cdx.json](npm-assistant.cdx.json) — 도우미 중계의 npm 의존성
- [npm-web.cdx.json](npm-web.cdx.json) — 웹의 npm 의존성
- [platform.cdx.json](platform.cdx.json) — Dockerfile·Compose에 선언한 기반 이미지 태그 및 지도 데이터·PDF 폰트

기반 이미지 항목은 소스에서 참조하는 태그다. 빌드한 이미지 안에 설치된 운영체제 패키지와 이미지 다이제스트는 이미지 배포 단계에서 별도로 산출한다.
