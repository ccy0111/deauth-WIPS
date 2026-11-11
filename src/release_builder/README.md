# Release Builder

루트 `VERSION`을 단일 버전 원본으로 사용해 Kali Linux용 `.deb`와 GPL 대응 소스를 조립한다. 제품 런타임 package와 command만 `/opt/deauth-wips`에 포함하고 데이터셋, 개발 도구, 로컬 테스트와 캐시는 제외한다.

`config/debian/product-revision`이 있으면 제품 패키지에만 Debian 리비전을 붙여 `release/<version>-<revision>/`에 생성한다. 앱과 스트리머의 버전 원본은 계속 `VERSION`을 사용한다.

기본 빌드는 깨끗한 Git 작업 트리와 `dpkg-deb`를 요구한다. `SOURCE_DATE_EPOCH` 또는 현재 Git commit 시각으로 archive 및 package tree의 timestamp를 정규화한다.

```bash
python3 cmd/build-release
```

`--stage-only`는 `dpkg-deb` 없이 package root를 만들어 구조를 검사하는 개발 옵션이다. `--allow-dirty`와 `--force`는 공식 릴리스가 아닌 명시적 검증·재생성에서만 사용한다.

`python3 cmd/build-demo-release`는 `release/<version>/mock-streamer/`에 독립 Mock Packet Streamer 패키지를 만든다. GitHub 릴리스에는 제품 `.deb`, 스트리머 `.deb`, 두 패키지의 대응 소스를 담은 제품 빌더의 소스 압축 파일을 첨부한다. 체크섬은 로컬 검증에 사용한다.
