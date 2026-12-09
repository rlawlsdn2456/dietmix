# 고고 자연과학 워크벤치 (Archaeo-Science Workbench)

**바로 쓰기:** https://rlawlsdn2456.github.io/dietmix/workbench/ (회원가입 없음, 무료, MIT)

동위원소·고환경 자료를 브라우저 안에서 분석하는 도구입니다. 계산은 [Pyodide](https://pyodide.org)(브라우저 안 파이썬: NumPy·SciPy·pandas·matplotlib)로 하며, 자료는 서버로 전송되지 않습니다. 처음 열 때 파이썬 엔진(약 30 MB)을 내려받고, 이후에는 브라우저 캐시를 씁니다.

## 탭 구성 (1단계)

| 탭 | 하는 일 | 예제 |
|---|---|---|
| **통계·시각화** | 기술통계(정규성 Shapiro), 집단 비교(Levene, Student/Welch t + Hedges g, Mann–Whitney + 순위이연 r, ANOVA + η², Welch ANOVA, Kruskal–Wallis + ε²), 사후검정(Games–Howell, Dunn–Holm), 상관(Pearson/Spearman, Holm 보정), PCA(표준화, 바이플롯·스크리), 산점도(95% 타원), 상자그림 | `examples/stats_example.xlsx` (연해주·아무르·한반도 인골 콜라겐, 공개 문헌) |
| **아이소스케이프** | 정규/보편 크리깅(OK/UK), IDW, 변이도 자동 적합(구형·지수·가우스, Cressie 가중최소제곱), 순열 포락선, Moran's I(원값·교차검증 잔차, 순열 p), 일개체제외 교차검증(ME·MAE·RMSE·R²·RMSSE)과 방법 비교, 볼록껍질+완충/육지 마스크 | `examples/isoscape_example.xlsx` (**모의자료**) |
| **식단(MixSIAR)** | 상위 폴더의 dietmix 앱으로 연결 | — |
| **공개 자료실** | 출처가 공개된 자료 목록. '분석에 쓰기'로 바로 불러오기. 등록 신청은 GitHub 이슈 양식 | `registry/index.json` |

결과물:
- 그림: SVG(글자 편집 가능, 나눔고딕), PNG 300 dpi, PDF.
- 표: 표마다 CSV, 전체를 엑셀 한 파일로.
- 아이소스케이프 지도: QGIS용 Esri ASCII 격자(`.asc`, 예측값·표준오차)와 `.prj`(WGS84), 지점 CSV, 구글 어스용 KML, GeoJSON. 웹 지도(OpenStreetMap·OpenTopoMap, 선택적으로 VWorld 키)에 겹쳐 보고, 지점을 누르면 구글 어스로 열 수 있습니다.

## 통계적 유의성 해석 요령
- **집단 비교:** 정규성(Shapiro)과 등분산(Levene) 결과로 권장 검정에 ✓ 표시를 합니다. 효과크기(η², ε², g, r)를 p값과 함께 보고하세요.
- **아이소스케이프:** Moran's I(원값)의 순열 p < 0.05이면 공간 자기상관이 있어 보간 근거가 있습니다. 교차검증 잔차의 Moran's I가 유의하지 않으면 모형이 공간 구조를 충분히 설명한 것입니다. RMSSE가 1에 가까우면 표준오차가 적절합니다. 변이도 점이 순열 포락선 밖에 있으면 무작위 배치로 설명되지 않는 공간 구조입니다.

## 로컬에서 실행
Pyodide 워커가 파일을 `fetch`하므로 `file://`로는 열리지 않습니다. 저장소 최상위에서 `python -m http.server`를 실행하고 http://localhost:8000/workbench/ 를 엽니다.

## 파일 구조
- `index.html`, `css/`, `js/app.js`(화면), `js/i18n.js`(한/영), `js/pyworker.js`(Pyodide 워커)
- `py/wb_common.py`, `py/wb_stats.py`, `py/wb_isoscape.py`, `py/wb_api.py`: 분석 코드. 일반 파이썬에서도 그대로 쓸 수 있고, `tests/test_workbench.py`가 검증합니다.
- `fonts/NanumGothic-Regular.ttf`(SIL OFL 1.1): 그림의 한글 글꼴.

## 다음 단계(예정)
MaxEnt/SDM(elapid, PaleoClim 기후층), QGIS 조판관리자 같은 지도 도판 편집기, 유적 위치 등록(구글 지도·KML 가져오기), 국가유산청 공간정보·IsoArch·국토지리정보원 연동.

---

## English summary
A browser workbench for archaeological science data. Analyses run in Python inside the browser (Pyodide), and no data leave the browser. Phase 1 has a **Statistics** tab (descriptive statistics, group tests with effect sizes and post-hoc tests, correlation, PCA, publication figures) and an **Isoscape** tab (ordinary/universal kriging and IDW with fitted variograms, permutation envelopes, Moran's I, leave-one-out cross-validation, land masks, QGIS ASCII-grid, KML and GeoJSON export). A GitHub-based **data registry** lists data sets with published sources; submit new ones with the issue form. Run locally with `python -m http.server` from the repository root.
