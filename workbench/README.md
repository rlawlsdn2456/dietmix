# 고고 자연과학 워크벤치 (Archaeo-Science Workbench)

**바로 쓰기:** https://rlawlsdn2456.github.io/dietmix/workbench/ (회원가입 없음, 무료, MIT)

동위원소·고환경 자료를 브라우저 안에서 분석하는 도구입니다. 계산은 [Pyodide](https://pyodide.org)(브라우저 안 파이썬: NumPy·SciPy·pandas·matplotlib)로 하며, 자료는 서버로 전송되지 않습니다. 처음 열 때 파이썬 엔진(약 30 MB)을 내려받고, 이후에는 브라우저 캐시를 씁니다.

## 탭 구성 (1단계)

### 통계·시각화
1. **시료 성격**을 고릅니다: 인골·치아 / 동물뼈·치아 / 식물 / 물 / 유기물(토양·퇴적물·잔존물) / 기타. 시료유형 열, 시트 이름, 열 구성으로 자동 판별하고 바꿀 수 있습니다.
2. **조건 열**을 지정합니다(열 이름으로 자동 지정, 직접 바꿀 수 있음).
   - 인골: 유적, 지역, 절대연대, 시대, 문화, 성별, 연령, 기타(질병·병리), 부위
   - 동물: 종, 세부·아종, 성별, 연령, 가축·야생, 부위, 유적, 지역, 시대, 절대연대
   - 식물: 분류군, 부위, 탄화 여부, 광합성 경로(C3/C4), 유적, 지역, 시대, 절대연대
   - 물: 수원, 지역, 채수 시기, 고도 · 유기물: 시료 종류, 유적, 층위, 깊이, 시대, 절대연대
3. **행 필터**(최대 3개)로 일부만 분석합니다(예: 성별 = 여, 연령대 = 성인).
4. **분석 항목**을 고릅니다.
   - 기술통계·정규성
   - 여러 조건별 집단 비교(모수·비모수, 효과크기)와 사후검정(Games–Howell, Dunn–Holm)
   - 이원분산분석(Type II, 상호작용 그림)
   - 교차표 검정(카이제곱, Fisher, Cramér's V)
   - 연속 조건(연대·연령·깊이·고도)에 따른 회귀와 Spearman
   - 상관(Holm 보정), PCA
   - 동위원소 니치 면적 SEA·SEAc·TA와 SEAc 중첩
   - 이상치 점검(Tukey)
   - 특수 분석: 콜라겐 C:N 품질 기준, Δ¹³C(탄산염 − 콜라겐), 천수선(LMWL)·d-excess, C₃·C₄ 구분
5. **권장 분석:** 자료를 넣으면 시료 성격, 조건 열, 집단 크기, 정규성을 보고 권장 분석과 그 이유를 결과 칸 위에 보여 주고, 왼쪽 설정에 미리 반영합니다.

6. **자료 표 — 직접 입력·편집:** 엑셀을 불러오면 표로 들어오고, 분석은 이 표로 합니다. 표를 고치면 분석 설정과 권장 분석이 다시 계산됩니다.
   - 칸 편집, 엑셀 블록 붙여넣기, 행·열 추가와 삭제, 열 이름 바꾸기, 엑셀·CSV 저장, 이 브라우저 안 자동 보관을 지원합니다.
   - **열 역할:** 열 이름 아래 칸에서 그 열의 역할(분석 변수, 시대, 성별, 종 …)을 고르면 왼쪽 설정에 바로 반영됩니다.
   - **요소(열) 추가:** 시료 성격에 맞는 조건 열(성별·연령·병리·14C연대·종·아종 …)과 측정값 열(δ13C 콜라겐·탄산염, C:N, %C, %N …)을 메뉴에서 골라 추가합니다. 직접 이름을 입력할 수도 있습니다.
   - **계산 열:** 두 열(또는 열과 숫자)을 더하기·빼기·곱하기·나누기 한 새 열을 만듭니다(예: Δ13C = d13C_탄산염 − d13C_콜라겐). 만든 열은 분석 변수로 자동 선택됩니다.
   - **입력 도움:** 성별·병리·연령·시대 같은 열은 자주 쓰는 값이 자동완성으로 나옵니다.
   - **새 빈 표:** 지금 고른 시료 성격에 맞는 열로 빈 표를 만듭니다.

예제 `examples/stats_example.xlsx`의 시트는 다음과 같습니다.
- 인골·동물·식물·물·유기물 시트: 각각 **모의자료**입니다. 시트를 바꾸면 시료 성격과 권장 분석이 바뀝니다.
- `실제_인골(문헌)`: 연해주·아무르·한반도 인골 콜라겐의 공개 문헌 자료입니다.

### 아이소스케이프
- **동위원소·재료:** δ¹⁸O 물, δ¹⁸O 탄산염(VPDB), δ¹⁸O 인산염, δ¹³C 콜라겐, δ¹³C 탄산염, δ¹⁵N 콜라겐, δ³⁴S, δ²H, ⁸⁷Sr/⁸⁶Sr 중에서 고릅니다. 열 이름(`d13C_콜라겐`, `d13C_탄산염`, `d18O_탄산염_VPDB` 등)으로 자동 판별하며, 재료별 해석 주의를 함께 보여 줍니다.
- **변환:** 탄산염 δ¹⁸O를 VPDB에서 VSMOW로 바꾸거나(Coplen et al. 1983), 탄산염·인산염 δ¹⁸O를 음용수 δ¹⁸O로 바꿉니다(Chenery et al. 2012; Daux et al. 2008).
- **좌표:** 위도·경도 두 열 또는 GPS 한 열로 넣습니다. 십진수, 도분초(`35°13'43.3"N`, `북위 35도 13분`), 구글 지도에서 복사한 `35.22870, 128.88940`을 모두 읽습니다. 위도·경도가 뒤바뀌었으면 자동으로 바로잡습니다.
- **자료 표 — 직접 입력·편집:** 엑셀을 불러오면 표로 들어오고, 분석은 이 표로 합니다. 엑셀 없이 처음부터 입력해도 됩니다.
  - 칸을 눌러 고칩니다. Enter를 누르면 아래 칸으로 가고, 마지막 행에서 누르면 새 행이 생깁니다.
  - 엑셀에서 여러 칸을 복사해 붙여넣을 수 있습니다.
  - 행·열을 추가하거나 지울 수 있고, 열 이름을 눌러 바꿀 수 있습니다.
  - 엑셀이나 CSV로 저장합니다. 작업 중인 표는 이 브라우저에만 자동 보관되고, 다음에 「지난 작업 표 불러오기」로 되살립니다.
- **위치 추가:**
  - 「지도에서 찍어 추가」를 누른 뒤 지도를 누르면 그 위경도가 표에 들어갑니다. 선택한 행에 좌표가 비어 있으면 그 행에 넣고, 아니면 새 행을 만듭니다.
  - 마커를 끌어 위치를 고칠 수 있고, 마커를 누르면 구글 지도·구글 어스 링크가 나옵니다.
  - 좌표 붙여넣기 칸은 `35.2287, 128.8894`, 도분초, 구글 지도 주소(장소 핀 `!3d…!4d…` 또는 `@위도,경도`), OpenStreetMap 주소를 읽습니다. 구글 지도의 짧은 공유 링크(maps.app.goo.gl)는 브라우저에서 열어 볼 수 없으므로, 구글 지도에서 위치를 오른쪽 클릭해 좌표를 복사해 붙여넣으세요.
  - 유적·지명을 검색해 추가할 수 있습니다(OpenStreetMap Nominatim). 위치를 확인하기 쉽게 위성 영상(Esri) 배경지도도 고를 수 있습니다.
- **분석:** 정규/보편 크리깅과 IDW, 변이도 자동 적합과 순열 포락선, Moran's I, 일개체제외 교차검증, 마스크.
- **예제** `examples/isoscape_example.xlsx`(모두 모의자료):
  - `콜라겐`: 위도·경도 두 열. 사람과 초식동물이 섞여 있어 '부분집합'으로 고르는 연습을 할 수 있습니다.
  - `법랑질_탄산염`: 구글 지도 형식의 GPS 열 하나
  - `물_강수`: 도분초 표기
  - `GPS_입력_안내`, `빈_양식`

### 결과 받기와 요약 문서 (두 탭 공통)
- **요약 카드:** 결과 맨 위에 방법 서술과 주요 결과 문장이 자동으로 나옵니다(한국어·영어). 「글 복사」로 논문·보고서 초안에 붙여넣을 수 있습니다.
  - 방법 서술: 검정 방법, 효과크기, 사후검정, 유의수준, 사용 소프트웨어
  - 주요 결과: 통계량, 자유도, p, 효과크기, 유의한 쌍
- **전체 결과 ZIP:** 한 번에 다음을 받습니다.
  - 보고서(HTML·Word)와 요약 글(.txt)
  - 결과 엑셀(요약 시트 + 모든 표), 입력 자료 엑셀
  - 그림(SVG·PNG 300dpi)
  - 아이소스케이프는 지도 파일(.asc·.prj·CSV·KML·GeoJSON)도 함께
- **보고서 Word(.docx):** 분석 개요, 방법, 주요 결과, 권장 분석, 참고 사항, 그림, 표가 들어간 A4 문서입니다. 60행이 넘는 표는 앞부분만 넣고 전체는 엑셀에 있다고 표시합니다.
- **보고서 HTML, 인쇄·PDF:** 브라우저에서 바로 보거나, 인쇄 창에서 'PDF로 저장'을 고릅니다.
- 그림마다 SVG·PNG·PDF, 표마다 CSV, 모든 표를 엑셀로 받는 기능도 그대로 있습니다.
- 자동으로 쓴 문장은 초안이니 연구자가 검토해 쓰십시오.

| 그 밖의 탭 | 하는 일 |
|---|---|
| **식단(MixSIAR)** | 상위 폴더의 dietmix 앱으로 연결 |
| **공개 자료실** | 출처가 공개된 자료 목록. '분석에 쓰기'로 바로 불러오기. 등록 신청은 GitHub 이슈 양식 (`registry/index.json`) |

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
- `py/wb_common.py`, `py/wb_profile.py`(시료 성격·조건 열·권장 분석), `py/wb_stats.py`, `py/wb_isoscape.py`, `py/wb_api.py`: 분석 코드. 일반 파이썬에서도 그대로 쓸 수 있고, `tests/test_workbench.py`가 검증합니다.
- `fonts/NanumGothic-Regular.ttf`(SIL OFL 1.1): 그림의 한글 글꼴.

## 다음 단계(예정)
MaxEnt/SDM(elapid, PaleoClim 기후층), QGIS 조판관리자 같은 지도 도판 편집기, 유적 위치 등록(구글 지도·KML 가져오기), 국가유산청 공간정보·IsoArch·국토지리정보원 연동.

---

## English summary
A browser workbench for archaeological science data. Analyses run in Python inside the browser (Pyodide), and no data leave the browser. Phase 1 has a **Statistics** tab (sample types — human, animal, plant, water, organic — with their condition columns; row filters; group tests with effect sizes and post-hoc tests for several conditions, two-way ANOVA, cross-tabulation, regression on dates or ages, correlation, PCA, isotopic niche areas (SEAc), outliers, C:N screening, Δ13C carbonate–collagen, meteoric water lines, C3/C4 classes; and recommended analyses for the loaded data) and an **Isoscape** tab (isotope and material choice — δ18O water/carbonate/phosphate, δ13C collagen/carbonate, δ15N, δ34S, δ2H, 87Sr/86Sr — with carbonate/phosphate-to-drinking-water conversions; coordinates as two columns, one GPS column or degrees-minutes-seconds; ordinary/universal kriging and IDW with fitted variograms, permutation envelopes, Moran's I, leave-one-out cross-validation, land masks, QGIS ASCII-grid, KML and GeoJSON export). A GitHub-based **data registry** lists data sets with published sources; submit new ones with the issue form. Run locally with `python -m http.server` from the repository root.
