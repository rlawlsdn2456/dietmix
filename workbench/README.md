 The **GIS tab** adds a map with layers, DEMs, terrain, spatial statistics, SDM and SPD and a layout composer; its **MaxEnt · SDM workbench** keeps presences and environmental or palaeoenvironmental measurements in separate sheets, builds covariates on one DEM-matched grid (terrain and D8 hydrology, interpolated sheet data, OSM water, vector files, WorldClim / PaleoClim / CHELSA rasters), runs MaxEnt, GLM or random forest with editable settings or a settings sheet that runs everything automatically, and exports GeoTIFF, ASCII and CSV results.# 고고 자연과학 워크벤치 (Archaeo-Science Workbench)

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
- **변환:** 탄산염 δ¹⁸O를 VPDB에서 VSMOW로 바꾸거나(Brand et al. 2014, IUPAC: 1.03092 × δ + 30.92), 탄산염·인산염 δ¹⁸O를 음용수 δ¹⁸O로 바꿉니다(Chenery et al. 2012; Daux et al. 2008).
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

### 공간·환경 분석 (GIS)
지도, 레이어 패널, 유적·자료 표로 이루어지고, 왼쪽에 다섯 가지 분석이 있습니다. 결과 레이어는 지도에 바로 올라가고, 표·그림·요약 문장은 지도 아래에 나옵니다.

**레이어 패널(QGIS 방식)**
- 켜기·끄기, 투명도, 순서(▲▼), 삭제, 내려받기(래스터 .asc + .prj, 벡터 GeoJSON)를 지원합니다.
- 배경지도: OSM, OpenTopoMap, 위성(Esri), VWorld(키 입력 시), 흰 바탕
- 점 기호(✎):
  - 단일 기호
  - 범주별 색(예: 시대)
  - 값 단계별 색(예: δ13C)
  - 파이 차트(종·식이원 구성비 등 숫자 열, 크기를 합계에 비례하게 할 수 있음)
  - 이름표

**유적·자료 표**
- 엑셀처럼 편집하고, 지도에서 찍거나 좌표·구글 지도 링크를 붙여넣거나 OSM 검색으로 위치를 추가합니다.
- 엑셀·KML(구글 어스)·GeoJSON으로 저장합니다.

**① DEM·환경 레이어**
- 지도 범위의 DEM 받기: AWS 지형 타일(Mapzen/Tilezen, SRTM 등 기반, 한국 약 30 m). 바다 지우기 옵션은 해안과 이어진 0 m 이하만 지우고 삼각주 저지대는 남깁니다.
- 파일 올리기:
  - GeoTIFF(여러 밴드 포함), ASCII 격자, SRTM .hgt를 읽습니다.
  - 좌표계는 파일에서 읽거나 직접 고릅니다: EPSG:4326, 5186·5185·5187·5188(국토지리정보원 TM), 5179(UTM-K), 5174, 32652, 3857.
  - WGS84 위경도 격자로 재투영합니다(pyproj).
- 자료원 안내:
  - 국토지리정보원 국토정보플랫폼(수치표고모델)
  - NASA Earthdata(SRTMGL1, NASADEM, ASTER GDEM)
  - **구글 어스 엔진 스크립트:** 지금 지도 범위의 SRTM DEM과 WorldClim 변수를 GeoTIFF로 내보냅니다.
  - **PaleoClim:** 고기후 모델(PCM) 시기별 생물기후변수
- 레이어 묶음(시기): 같은 변수 이름으로 시기별 레이어를 올리면 SDM을 그 시기로 투영합니다.
- 아이소스케이프 탭의 결과를 레이어로 가져올 수 있습니다.

**② 지형 분석**
- 음영기복(단일·다방향), 고도 색, 경사도, 사면 향(Horn 1981, GDAL·QGIS와 같은 방식), TPI(Weiss 2001), TRI(Riley et al. 1999)
- 등고선: 간격 자동 또는 직접. 계곡선은 굵게, 0 m 선은 생략합니다.
- 보행 시간 권역: Tobler 보행 함수, 오르막·내리막을 구분하는 Dijkstra 최단경로. 30·60·120분 등시선과 권역 면적을 냅니다.
- 가시권: 단일 또는 누적. 지구 곡률·굴절을 보정합니다.
- 지점 값 추출: 래스터 값을 표에 새 열로 넣습니다.

**③ 공간통계·입지**
- 최근린지수(Clark–Evans), Ripley L 함수: 같은 영역 무작위 배치(CSR) 몬테카를로 포락선으로 유의성을 봅니다.
- 평균 중심과 표준편차 타원: 시대별로 그려 분포의 이동을 비교합니다.
- 커널밀도: 대역폭 자동(Scott) 또는 직접, 가중치 열을 쓸 수 있습니다.
- Getis–Ord Gi* 핫스폿: 예를 들어 δ15N 같은 값의 국지적 군집을 찾습니다.
- 유적 입지 대 무작위 배경: KS·Mann–Whitney 검정과 효과크기, 향은 8방위 χ²·Rayleigh 검정

**④ 분포 모형(SDM)**
- **MaxEnt:** maxnet·elapid와 같은 가중 로지스틱 정식화입니다(Fithian & Hastie 2013; Phillips et al. 2017).
  - 특성: 선형·이차·곱·힌지
  - 정칙화 배수 β, cloglog 출력
- GLM, 랜덤포레스트도 고를 수 있습니다.
- 평가: 무작위 또는 공간 블록 교차검증 AUC, 순열 중요도, 반응곡선, ROC, 10% 누락 기준값과 면적
- 다른 시기 레이어 묶음으로 투영하고, 학습 범위 밖 조건 비율을 함께 냅니다.
- 처음 실행할 때 scikit-learn을 내려받습니다.

**MaxEnt·SDM 작업대** (GIS 탭 맨 위 ‘MaxEnt·SDM 작업대’ 단추, 또는 주소 끝 `#sdm`)

위의 ④는 그대로 두고, 환경·고환경 자료를 따로 넣고 설정을 자세히 바꿀 수 있는 작업대를 더했습니다.
- **자료 시트:** 출현 지점(특정 종의 동식물·인골 출토지, 특정 문화·시대 유적) 시트와, 환경·고환경 자료 시트(토양·물·식물의 87Sr/86Sr·δ18O, 지질, 꽃가루 복원 기온 등 위치가 있는 측정값)를 탭으로 나눠 엑셀처럼 고치고, 붙여넣고, 지도에서 찍어 더합니다. 시트를 얼마든지 더할 수 있습니다.
- **① 범위와 DEM 격자:** 출현 지점 + 완충 km, 지금 지도 화면, 또는 좌표로 범위를 정하면 그 지역 DEM(AWS 지형 타일)을 받아 해상도(m)에 맞춘 분석 격자를 만듭니다. 모든 변수가 이 격자에 맞춰집니다. 일반 GIS ①에서 불러온 DEM(국토지리정보원 GeoTIFF 등)을 쓸 수도 있습니다.
- **② 환경 변수 만들기**
  - 지형·수문: 고도, 경사, 북향성·동향성, TPI, TRI, DEM 유로(우선순위 홍수 채움 + D8 흐름 누적)까지 거리, 지형습윤지수 TWI, 바다까지 거리
  - 시트 자료: 숫자는 IDW·정규 크리깅, 글자(지질·토양형)는 최근린 범주로 격자를 채웁니다. 시기 열이 있으면 시기마다 따로 만듭니다(예: 현재·MH).
  - 수계·수역: OpenStreetMap(Overpass)의 하천·운하·호수·저수지·해안선까지 거리
  - 기후·고기후 래스터: GeoTIFF·ASCII 또는 내려받은 ZIP 묶음(PaleoClim·WorldClim·CHELSA)을 그대로 올리면 범위만 잘라 격자에 맞춥니다. bio 번호와 PaleoClim 시기 코드(LH·MH·EH·YDS·BA·HS1·LGM·LIG …)를 파일 이름에서 읽고, 값 배율(예: 0.1)을 줄 수 있습니다. COG 주소(CHELSA 등)를 바로 읽는 기능은 실험적입니다.
  - 벡터: 지질도·토양도·하천·해안선을 GeoJSON, SHP(ZIP), KML로 올려 다각형 범주나 거리 변수로 만듭니다.
- **③ 변수 목록:** 범위·결측 비율·자료원을 보고 모형에 쓸 변수를 고릅니다. 변수마다 지도 보기, GeoTIFF 받기, 지우기가 있습니다. 시기가 없는 변수(지형·지질)는 모든 시기에 공통으로 쓰입니다.
- **④ 출현 자료:** 시트나 일반 GIS 표에서, 열·값으로 거른 대상(예: 대상 = 취락)을 씁니다.
- **⑤ 모형 설정:** MaxEnt(특성·β)·GLM·랜덤포레스트, 배경 수와 영역(격자 전체 / 출현 지점 반경), 교차검증(겹·공간 블록), 이진 기준값(10% 누락·최소 출현값·민감도+특이도 최대·고정값), 학습 시기와 투영 시기, 난수 씨앗
- **⑥ 결과:** 적합도·이진·투영 지도(지도 위 레이어, 조판에서 바로 사용), 반응곡선(범주 변수는 막대), 변수 중요도, ROC, 평가표, 출현-배경 환경값 비교, 다중공선성(VIF·|r| ≥ 0.7 쌍)
  - 내려받기: GeoTIFF(EPSG:4326, QGIS·ArcGIS용), ASCII 격자(.asc + .prj), 지점별 환경값·예측값 CSV, 반응곡선 CSV, 모든 변수 GeoTIFF ZIP, 보고서·그림·지도 파일이 든 전체 ZIP
- **설정 시트와 자동 실행:** 엑셀의 ‘설정’ 시트(항목·값 두 열)가 단계 패널을 채웁니다. ‘자동실행 = 예’이면 불러오자마자 ①~⑥을 실행합니다. ‘작업을 엑셀로 저장’은 지금 설정을 ‘설정’ 시트로 함께 저장하므로 같은 분석을 다시 돌릴 수 있습니다. 주요 항목: 분석대상, 출현시트, 거르기열·거르기값, 범위, 완충km, 해상도m, DEM, 지형변수, 하천집수km2, OSM수계, 시트변수(`시트 | 열 | IDW/크리깅/범주/자동 | 시기열`, 여러 줄), 사용변수, 모형, 특성, 베타, 배경수, 배경영역, 교차검증겹·방식, 기준값, 학습시기, 투영시기, 자동실행
- **예제:** `examples/sdm_example.xlsx` — 김해 일대 지형 위의 **모의** 청동기 취락 64곳·패총 22곳, 생물이용 Sr 60점, 지질 170점, 현재·중기 홀로세 기온 지점. ‘예제 불러오기 → 자동 실행’을 누르면 약 30초 안에 결과가 나옵니다. 거르기값을 ‘패총’으로 바꾸면 다른 대상을 모형화합니다.

**⑤ 방사성탄소 SPD (rcarbon 방식)**
- IntCal20·Marine20(ΔR) 보정, 개별 연대 68.3·95.4% HPD(cal BP와 BC/AD)
- 유적별 묶음(h년), 연대별 정규화 여부, 이동평균
- 지수·균등·선형 귀무모형 몬테카를로 검정: 95% 포락선, 번성·쇠퇴 구간, 전체 p
- 집단(지역·시대) 순열 검정

**조판(지도 도판) 편집 — QGIS 조판관리자 방식**
- 용지: A3·A4·A5·Letter, 가로·세로
- 요소: 지도틀, 범례(레이어 기호에서 자동, 칸에 맞게 글자 크기 자동), 축척 막대와 1:N, 방위표, 경위도 격자와 좌표 표기, 제목·글상자, 위치도(인셋), 분석 그래프(다른 탭 결과 그림), 이미지
- 편집: 끌어서 옮기기, 모서리로 크기 조절, 화살표 키로 1 mm 이동
- 지도틀 설정: 배경지도(타일 또는 단순 벡터 육지·바다), 축척 1:N 직접 입력, 확대·축소·이동, 등고선 숫자(겹침 방지)
- 레이어 켜기·순서·기호는 GIS 탭 레이어 패널을 그대로 따릅니다.
- 내보내기: PNG 300 dpi, PDF(300 dpi 이미지), SVG(벡터, 일러스트레이터·잉크스케이프에서 편집 가능). 조판을 저장하고 다시 열 수 있습니다.

**예제:** `examples/gis_example.xlsx`
- 김해 일대 실제 지형 위에 시대별 입지 선호를 다르게 준 **모의** 유적 45곳(종 구성·동위원소 포함)
- 모의 14C 연대 104건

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

## 설명서와 인용

- 사이트의 **설명서·인용** 탭(`#manual`)에 방법 이해, 탭별 사용 순서, 인용 사항, 참고문헌 전체가 있습니다. 원문: `docs/manual.ko.md`, `docs/manual.en.md`, `docs/references.md`.
- 모든 분석 결과에 그 분석의 인용 안내와 참고문헌이 붙고, 보고서·ZIP·결과 엑셀에도 들어갑니다(`py/wb_cite.py`).
- 식단 탭은 MixSIAR의 모형 구조를, MaxEnt는 Maxent의 모형을 독립적으로 다시 구현한 것입니다. 발표할 때 MixSIAR 매뉴얼(Stock & Semmens 2016)·Stock et al. (2018)과 Phillips et al. (2006, 2017)·Phillips & Dudík (2008)을 인용해야 합니다.
- RustGIS용 시험 플러그인: `../plugins/rustgis-archaeo`.

## 통계적 유의성 해석 요령
- **집단 비교:** 정규성(Shapiro)과 등분산(Levene) 결과로 권장 검정에 ✓ 표시를 합니다. 효과크기(η², ε², g, r)를 p값과 함께 보고하세요.
- **아이소스케이프:** Moran's I(원값)의 순열 p < 0.05이면 공간 자기상관이 있어 보간 근거가 있습니다. 교차검증 잔차의 Moran's I가 유의하지 않으면 모형이 공간 구조를 충분히 설명한 것입니다. RMSSE가 1에 가까우면 표준오차가 적절합니다. 변이도 점이 순열 포락선 밖에 있으면 무작위 배치로 설명되지 않는 공간 구조입니다.

## 로컬에서 실행
Pyodide 워커가 파일을 `fetch`하므로 `file://`로는 열리지 않습니다. 저장소 최상위에서 `python -m http.server`를 실행하고 http://localhost:8000/workbench/ 를 엽니다.

## 파일 구조
- `index.html`, `css/`, `js/app.js`(화면), `js/i18n.js`(한/영), `js/pyworker.js`(Pyodide 워커)
- `py/wb_common.py`, `py/wb_profile.py`(시료 성격·조건 열·권장 분석), `py/wb_stats.py`, `py/wb_isoscape.py`, `py/wb_gis.py`(래스터·지형·공간통계), `py/wb_sdm.py`(MaxEnt·GLM·RF), `py/wb_sdmprep.py`(SDM 격자·수문·시트 보간·벡터·GeoTIFF), `py/wb_spd.py`(보정·SPD), `py/wb_report.py`, `py/wb_api.py`: 분석 코드.
- `js/gis.js`(GIS 탭), `js/sdm.js`(MaxEnt·SDM 작업대), `js/layout.js`(조판), `js/editor.js`(자료 표), `js/report.js`(보고서·ZIP) 일반 파이썬에서도 그대로 쓸 수 있고, `tests/test_workbench.py`가 검증합니다.
- `fonts/NanumGothic-Regular.ttf`(SIL OFL 1.1): 그림의 한글 글꼴.

## 다음 단계(예정)
국가유산청 공간정보·IsoArch 자료 직접 연동, 유역 분석, 조판 템플릿 공유, R 연동.

---

## English summary
A browser workbench for archaeological science data. Analyses run in Python inside the browser (Pyodide), and no data leave the browser. Phase 1 has a **Statistics** tab (sample types — human, animal, plant, water, organic — with their condition columns; row filters; group tests with effect sizes and post-hoc tests for several conditions, two-way ANOVA, cross-tabulation, regression on dates or ages, correlation, PCA, isotopic niche areas (SEAc), outliers, C:N screening, Δ13C carbonate–collagen, meteoric water lines, C3/C4 classes; and recommended analyses for the loaded data) and an **Isoscape** tab (isotope and material choice — δ18O water/carbonate/phosphate, δ13C collagen/carbonate, δ15N, δ34S, δ2H, 87Sr/86Sr — with carbonate/phosphate-to-drinking-water conversions; coordinates as two columns, one GPS column or degrees-minutes-seconds; ordinary/universal kriging and IDW with fitted variograms, permutation envelopes, Moran's I, leave-one-out cross-validation, land masks, QGIS ASCII-grid, KML and GeoJSON export). A GitHub-based **data registry** lists data sets with published sources; submit new ones with the issue form. Run locally with `python -m http.server` from the repository root.
