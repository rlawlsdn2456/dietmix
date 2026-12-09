/* UI text in Korean and English. Elements carry data-i18n="key" (text) or data-i18n-title / data-i18n-ph. */
const I18N = {
  ko: {
    brand: "고고 자연과학 워크벤치", brand_sub: "동위원소·고환경 자료의 통계·아이소스케이프·지도",
    tab_home: "처음", tab_stats: "통계·시각화", tab_iso: "아이소스케이프", tab_diet: "식단(MixSIAR)", tab_registry: "공개 자료실",
    engine_idle: "파이썬 대기", engine_loading: "파이썬 준비 중", engine_ready: "파이썬 준비됨", engine_error: "파이썬 오류",
    engine_first: "처음 한 번은 파이썬 계산 엔진(약 30MB)을 내려받아 1분 정도 걸립니다. 이후에는 브라우저에 저장됩니다.",
    home_title: "고고학 논문·보고서를 위한 자연과학 자료 분석 작업대",
    home_lead: "엑셀 자료를 분석 종류에 맞게 넣으면 통계표, 논문용 그림, 지도를 만듭니다. 계산은 이 브라우저 안의 파이썬(numpy·scipy·pandas·matplotlib)으로 하며, 자료는 서버로 전송되지 않습니다.",
    card_stats: "기술통계, 집단 비교 검정(모수·비모수, 효과크기, 사후검정), 상관분석, PCA. δ13C–δ15N 산점도, 상자그림, 바이플롯.",
    card_iso: "δ18O·87Sr/86Sr·δ13C 등의 공간 보간(크리깅·IDW). 변이도, Moran's I 유의성, 교차검증 오차, 불확실성 지도, QGIS용 격자 내보내기.",
    card_diet: "MixSIAR 구조의 베이지안 혼합모형으로 식이원 기여도를 추정합니다(R MixSIAR와 비교 검증).",
    card_registry: "공개된 자료 묶음을 불러와 바로 분석하고, 내 자료를 등록 신청합니다(GitHub 기반 공개 등록부).",
    open: "열기", roadmap_title: "다음 단계(개발 예정)",
    roadmap_items: "MaxEnt·SDM(elapid, PaleoClim 고환경 변수) · 지도 조판(범례·축척·방위·삽입 그래프, QGIS 조판관리자 방식) · 유적 등록(지도 클릭, 구글어스 KML) · 국가유산청·국토지리정보원(VWorld)·IsoArch 연동 · R 연동",
    data: "자료", load_file: "엑셀·CSV 파일 끌어 놓기 또는 선택", load_example: "예제 불러오기", get_example: "예제 엑셀 받기",
    sheet: "시트", rows_cols: "{r}행 × {c}열", no_data: "아직 자료가 없습니다.", preview: "미리보기(앞 5행)",
    options: "분석 설정", variables: "숫자 변수", group: "집단(비교 기준)", none: "없음", xy_plot: "산점도 축 (x, y)",
    corr_method: "상관계수", alpha: "유의수준 α", do_pca: "주성분분석(PCA)", do_ellipse: "산점도에 95% 타원",
    run: "분석 실행", running: "계산 중…", results: "결과", notes: "해석 안내", tables: "표", figures: "그림",
    dl_all_xlsx: "모든 표 엑셀로 저장", dl_csv: "CSV", dl_svg: "SVG(편집용)", dl_png: "PNG 300dpi", dl_pdf: "PDF",
    lat: "위도 열", lon: "경도 열", value: "값(동위원소) 열", subset: "부분집합(선택)", subset_col: "열", subset_val: "값",
    method: "보간 방법", m_ok: "정규 크리깅(OK)", m_uk: "보편 크리깅(UK, 선형 추세)", m_idw: "역거리가중(IDW)",
    vg_model: "변이도 모형", auto: "자동(교차검증 최소)", manual_vg: "변이도 직접 지정", nugget: "너깃", sill: "문턱값(sill)", range_km: "범위(km)",
    idw_power: "IDW 거듭제곱", grid_res: "격자 해상도(열 수)", mask: "예측 범위", mask_hull: "자료 볼록껍질 + 완충", mask_land: "육지만(동북아 기본지도)",
    mask_none: "사각형 전체", buffer: "완충 거리(km)", perms: "순열 횟수(유의성)", cmap: "색 척도",
    map: "지도", basemap: "배경지도", opacity: "투명도", show: "표시", show_pred: "예측값", show_se: "표준오차", show_points: "지점",
    dl_asc: "예측 격자 .asc(QGIS)", dl_asc_se: "표준오차 격자 .asc", dl_prj: "좌표계 .prj", dl_points: "지점·교차검증 CSV", dl_kml: "구글어스 KML", dl_geojson: "GeoJSON",
    open_earth: "구글어스에서 보기", vworld_key: "VWorld API 키(선택, 국토지리정보원 지도)", vworld_hint: "vworld.kr에서 무료 발급한 키를 넣으면 VWorld 배경지도·영상지도를 쓸 수 있습니다. 키는 이 브라우저에만 저장됩니다.",
    diet_title: "식단 기여도(MixSIAR) 분석", diet_lead: "베이지안 혼합모형 dietmix(MixSIAR 구조, R MixSIAR 3.1.12와 비교 검증)를 엽니다. 같은 사이트의 별도 앱입니다.",
    registry_title: "공개 자료실", registry_lead: "출처가 공개된 자료 묶음입니다. '분석에 쓰기'를 누르면 해당 탭으로 불러옵니다.",
    registry_submit: "내 자료 등록 신청", registry_submit_lead: "GitHub 이슈 양식으로 메타데이터를 적고 엑셀 파일을 첨부하면, 검토 후 공개 자료실에 등록됩니다(GitHub 계정 필요). 출판 전 자료는 공개 범위를 꼭 확인하세요.",
    use_in: "분석에 쓰기", type: "종류", region: "지역", period: "시기", n_samples: "시료 수", source: "출처", license: "이용 조건",
    privacy: "자료는 이 브라우저 밖으로 전송되지 않습니다.", footer: "MIT 라이선스 · 계산: Pyodide(브라우저 안 파이썬) · 지도: © OpenStreetMap 기여자",
    lang_note: "언어를 바꾸면 화면 글자는 바로 바뀌고, 결과 표·그림은 다시 실행할 때 바뀝니다.",
    err_need_data: "먼저 자료를 불러오세요.", err_need_vars: "숫자 변수를 하나 이상 고르세요.", done_in: "{s}초 걸렸습니다.",
    synthetic: "모의자료", coming_soon: "준비 중",
  },
  en: {
    brand: "Archaeo-Science Workbench", brand_sub: "Statistics, isoscapes and maps for isotope and palaeo-environmental data",
    tab_home: "Home", tab_stats: "Statistics", tab_iso: "Isoscapes", tab_diet: "Diet (MixSIAR)", tab_registry: "Data registry",
    engine_idle: "Python idle", engine_loading: "Loading Python", engine_ready: "Python ready", engine_error: "Python error",
    engine_first: "The first time, the Python engine (about 30 MB) is downloaded, which takes about a minute. It is cached afterwards.",
    home_title: "A workbench for the natural-science data of archaeological papers and reports",
    home_lead: "Load an Excel sheet into the analysis you need and get statistical tables, publication figures and maps. Everything runs in Python (numpy, scipy, pandas, matplotlib) inside this browser; your data never leave it.",
    card_stats: "Descriptive statistics, group tests (parametric and non-parametric, effect sizes, post hoc), correlation, PCA. δ13C–δ15N plots, box plots, biplots.",
    card_iso: "Spatial interpolation of δ18O, 87Sr/86Sr, δ13C and more (kriging, IDW): variogram, Moran's I significance, cross-validation error, uncertainty maps, grids for QGIS.",
    card_diet: "Bayesian mixing model with the MixSIAR structure for diet proportions (validated against R MixSIAR).",
    card_registry: "Load published data sets straight into an analysis, and submit your own (GitHub-based public registry).",
    open: "Open", roadmap_title: "Next (in development)",
    roadmap_items: "MaxEnt and SDM (elapid, PaleoClim variables) · map layout (legend, scale bar, north arrow, inset charts, like the QGIS layout manager) · site registration (map clicks, Google Earth KML) · Korea Heritage Service, NGII (VWorld) and IsoArch connections · R integration",
    data: "Data", load_file: "Drop or choose an Excel/CSV file", load_example: "Load example", get_example: "Download example",
    sheet: "Sheet", rows_cols: "{r} rows × {c} columns", no_data: "No data yet.", preview: "Preview (first 5 rows)",
    options: "Settings", variables: "Numeric variables", group: "Group (compare by)", none: "none", xy_plot: "Scatter plot axes (x, y)",
    corr_method: "Correlation", alpha: "Significance level α", do_pca: "Principal component analysis (PCA)", do_ellipse: "95% ellipses on the scatter plot",
    run: "Run", running: "Running…", results: "Results", notes: "Notes", tables: "Tables", figures: "Figures",
    dl_all_xlsx: "All tables to Excel", dl_csv: "CSV", dl_svg: "SVG (editable)", dl_png: "PNG 300 dpi", dl_pdf: "PDF",
    lat: "Latitude column", lon: "Longitude column", value: "Value (isotope) column", subset: "Subset (optional)", subset_col: "column", subset_val: "value",
    method: "Interpolation", m_ok: "Ordinary kriging (OK)", m_uk: "Universal kriging (UK, linear drift)", m_idw: "Inverse distance (IDW)",
    vg_model: "Variogram model", auto: "Auto (lowest CV error)", manual_vg: "Set the variogram manually", nugget: "nugget", sill: "sill", range_km: "range (km)",
    idw_power: "IDW power", grid_res: "Grid resolution (columns)", mask: "Prediction area", mask_hull: "Convex hull of data + buffer", mask_land: "Land only (NE Asia basemap)",
    mask_none: "Whole rectangle", buffer: "Buffer (km)", perms: "Permutations (significance)", cmap: "Colour scale",
    map: "Map", basemap: "Basemap", opacity: "Opacity", show: "Show", show_pred: "Prediction", show_se: "Standard error", show_points: "Points",
    dl_asc: "Prediction grid .asc (QGIS)", dl_asc_se: "SE grid .asc", dl_prj: "CRS .prj", dl_points: "Points + CV CSV", dl_kml: "Google Earth KML", dl_geojson: "GeoJSON",
    open_earth: "View in Google Earth", vworld_key: "VWorld API key (optional, Korean national maps)", vworld_hint: "With a free key from vworld.kr you can use the VWorld base and aerial maps. The key is stored only in this browser.",
    diet_title: "Diet proportions (MixSIAR)", diet_lead: "Opens dietmix, the Bayesian mixing model with the MixSIAR structure (validated against R MixSIAR 3.1.12). It is a separate app on the same site.",
    registry_title: "Data registry", registry_lead: "Data sets with published sources. 'Use in analysis' loads one into the matching tab.",
    registry_submit: "Submit a data set", registry_submit_lead: "Fill in the GitHub issue form and attach your Excel file; after review it is added to the registry (GitHub account needed). Check what you may publish before submitting unpublished data.",
    use_in: "Use in analysis", type: "Type", region: "Region", period: "Period", n_samples: "Samples", source: "Source", license: "Licence",
    privacy: "Your data never leave this browser.", footer: "MIT licence · computing: Pyodide (Python in the browser) · maps: © OpenStreetMap contributors",
    lang_note: "Switching language changes the interface at once; result tables and figures change when you run the analysis again.",
    err_need_data: "Load data first.", err_need_vars: "Choose at least one numeric variable.", done_in: "Finished in {s} s.",
    synthetic: "synthetic", coming_soon: "coming soon",
  },
};

const LANG = { cur: (() => {
  let saved = null;
  try { saved = localStorage.getItem("wb.lang"); } catch (e) { /* storage unavailable */ }
  if (saved === "ko" || saved === "en") return saved;
  return (navigator.language || "ko").toLowerCase().startsWith("ko") ? "ko" : ((navigator.language || "").toLowerCase().startsWith("en") ? "en" : "ko");
})() };
function t(key, vars) {
  let s = (I18N[LANG.cur] && I18N[LANG.cur][key]) || I18N.ko[key] || key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
  return s;
}
function applyI18n(root = document) {
  document.documentElement.lang = LANG.cur;
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); });
  root.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
}
