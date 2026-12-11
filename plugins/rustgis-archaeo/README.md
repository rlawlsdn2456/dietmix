# Archaeo-Science Workbench — RustGIS process plug-in (experimental)

워크벤치의 파이썬 분석을 [RustGIS](https://github.com/opengeos/RustGIS)의 도구로 붙이는 프로세스 플러그인입니다. RustGIS 데스크톱과 명령줄에서 동작하며 웹앱에서는 동작하지 않습니다.

| 도구 | 입력 | 출력 |
|---|---|---|
| Point Pattern (Clark–Evans, Ripley's L) | 점 레이어 | 통계 표, 볼록껍질·타원 레이어 |
| Radiocarbon SPD (IntCal20) | 14C 연대·오차 필드가 있는 레이어 | 보정 표, SPD 표, 귀무모형 검정 |
| MaxEnt Distribution Model | 출현 점 레이어 + 환경 격자(.asc) 폴더 | 적합도 GeoTIFF, 평가·중요도 표 |
| How to Cite (명령) | – | 인용 안내와 참고문헌 |

## 설치

1. 파이썬 3.10 이상과 `numpy scipy pandas matplotlib scikit-learn pillow`를 설치합니다.
2. 이 저장소를 내려받습니다(플러그인이 `workbench/py`의 분석 코드와 `scripts/dietmix/data/intcal20.14c`를 씁니다).
3. RustGIS에서 **Plugins › Plugin Manager › Settings › Add Plugin Folder…**로 이 폴더를 고르거나, `rustgis-cli plugins install ./plugins/rustgis-archaeo`.

## 상태

플러그인 규약(표준입력으로 요청 한 줄, 표준출력으로 `{"ok": …}`)대로 직접 호출해 세 도구와 명령이 응답하는 것을 확인했습니다. RustGIS 본체 안에서의 실행은 아직 확인하지 못했습니다.

## 인용

도구의 실행 메시지에 인용 안내가 함께 나옵니다. MaxEnt 도구는 Maxent 프로그램을 실행하지 않는 재구현이며, Phillips et al. (2006, 2017)과 Phillips & Dudík (2008)을 인용해야 합니다. 전체 목록은 `workbench/docs/references.md`.
