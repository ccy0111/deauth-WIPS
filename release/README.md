# release

`cmd/build-release`가 버전별 제품 산출물을 생성하는 위치다.

```text
release/<version>/
├── deauth-wips_<version>_all.deb
├── deauth-wips-<version>-source.tar.gz
├── RELEASE_NOTES.md
└── SHA256SUMS
```

`.deb`는 Kali Linux에서 만들고 설치·실행·제거를 검증한 뒤 같은 버전의 GitHub Release에 대응 소스와 함께 게시한다. 임시 package root는 `--stage-only` 검증에서만 생성한다.
