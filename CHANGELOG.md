# Changelog

## Workbench 0.11.0 (2026-12-21)

- **IsoriX tab** (`workbench/py/wb_isorix.py`, `js/isorix.js`): IsoriX-style origin inference for archaeological δ18O, δ2H and 87Sr/86Sr. prepsources aggregation (months filter); isofit with fixed effects (elev, lat_abs, lat_2, long, long_2), a Matérn spatial effect on great-circle distance (ν estimated or fixed), an uncorrelated effect and a residual dispersion model (bias-corrected log variances); conditional AIC model comparison and spatial-block CV RMSE; isoscape rasters (mean, mean_predVar, mean_residVar, mean_respVar, disp, disp_predVar) on a DEM fetched for the sources; calibfit wild (isoscape prediction covariance × slope²), lab, desk (presets: Daux et al. 2008, Chenery et al. 2012, Brand et al. 2014 conversion, same scale) and desk_inverse (pivot from summary statistics); calibscape; isofind p-value maps per sample and Fisher group maps, region table with find-site check; SYNTHETIC example; R script + data ZIP for the real package.
- **Guide** `workbench/docs/isorix_guide.ko.md`: functions, principles, the four variances, calibration methods, assignment test, archaeological cautions, how to read every output.
- New references: Courtiol & Rousset 2017, Courtiol et al. 2019, IsoriX package, Rousset & Ferdy 2014, Fisher 1925, Pollard et al. 2011.

## Workbench 0.10.0 (2026-12-20)

- **External data** (GIS tab, `js/external.js`): Korea Heritage Service designated heritage from a weekly snapshot of its open API (`scripts/fetch_khs.py`, `.github/workflows/khs.yml` → `workbench/data/khs_heritage.json`), filtered by kind, province, name and map view, added to the site table or as a map layer; IsoArcH measurements by country from the public export API of explorer.isoarch.org, organic and mineral measures joined by sample, loaded into the Statistics, Isoscape or site table with the dataset DOIs and licences.
- **Watersheds and streams** (GIS tab ②, `op_watershed`): priority-flood filling, D8 flow, upstream basin of each site outlet (snapped to the stream), stream network by upstream area, basin outlines and a table of total upstream area, own sub-basin area and relief.
- **R**: the Statistics table goes to R (`/data/stats.csv`) and Python (`T["stats"]`); CSVs written to `/out` can be loaded into the Statistics tab; a ZIP for desktop R holds the same data and the script with relative paths.
- **Layout templates**: a gallery (`workbench/layouts/index.json`: A4 landscape, A4 portrait report plate, A5 journal column) filled with the current map extent and charts, share links that carry the arrangement only (validated on opening), and a GitHub issue form to submit templates.

## Workbench 0.9.1 (2026-12-20)

- **Isotopic niche**: Bayesian standard ellipse areas SEA_B (conjugate inverse-Wishart posterior of the covariance, 4000 draws; median and 95% interval, boxplot with SEAc marked) and pairwise P(A < B); Layman metrics (NR, CR, TA, CD, NND, SDNND) per group; a figure editor under the niche plot (group colours, ellipse level SEAc or 50–99% prediction, hull and points, axis limits and labels, title, legend, size) that redraws in the engine and updates the downloads.

## Workbench 0.9.0 (2026-12-20)

- **Isotope–spatial recipes R1–R9** (`workbench/py/wb_recipes.py`, `js/recipes.js`, GIS tab ⑥): LISA and Gi* with FDR on covariate residuals; covariate isoscapes (IDW, OK, regression kriging, random forest) with mean and SD rasters and spatial-block cross-validated RMSE; geographic assignment (posterior surfaces, top-area share, QA curve); palaeoclimate delta method; sea-level scenarios; sequential-tooth cosine fits in the T12 columns; integration of assignment, habitat and travel time; a raster calculator.
- **MaxEnt/SDM**: automatic feature classes by number of presences, cross-validated OR10, continuous Boyce index, MESS maps for projections, features × β tuning table.
- **Code tab (Python, R)**: CodeMirror editors for Python in the workbench engine (tables, forms and rasters in scope) and for R through webR 0.6.1; cookbook templates; GeoTIFFs written by R to `/out` return to the map.
- New references: Anselin 1995, Benjamini & Hochberg 1995, Hengl et al. 2007, 2018, Valavi et al. 2019, Wunder 2010, Ma et al. 2020, Ramirez-Villegas & Jarvis 2010, Balasse et al. 2012, Passey & Cerling 2002, Hirzel et al. 2006, Muscarella et al. 2014, Kass et al. 2021.

## Workbench 0.8.0 (2026-12-20)

- **Data forms S00 and T01–T13** (`workbench/py/wb_forms.py`, GIS tab → "Import data forms"). Upload the form CSVs, the form workbook or a ZIP. Each form is checked against its field specification (required columns, types and ranges, code lists, unique and foreign keys, computed columns recomputed and compared, blank-only missing values) and the QC rules (C:N, yield, C:S/N:S, Sr 2SE, coordinate uncertainty, mixed isoscape materials, d-excess, presences per 1 km cell, T13 weight sums). The check table lists every problem with its spreadsheet row. Specimens (T02 at T01 sites, T07 values with include = Y) go to the GIS table, baselines (T05, isoscape rows) to the Isoscape tab, presences (T09 keep = Y) to the SDM workbench with feature classes chosen by the number of presences; a ChronoScape project workbook can be downloaded. The form workbook v1.0 can be uploaded as it is: its guide, field dictionary, QC and code sheets are skipped, the grey example rows (identified by their values or the words "예시 행", not by position), formula-only rows and the T13 sum row are not read as data, and the field dictionary is compared with the built-in specification (drift is reported). `scripts/make_forms_example.py` writes a synthetic set (`workbench/examples/forms_SYNTHETIC.zip`).
- **Raster colours you can change.** Every raster layer (DEM, isoscape, suitability …) has a 🎨 button: pick a colour ramp (terrain, gist_earth, cividis, viridis …), reverse it, or build your own gradient from two or three colours, and set the value range (empty = 2nd–98th percentile).
- **Export for QGIS and R.** The ⤓ button on a raster layer gives one ZIP: a Float32 GeoTIFF (NoData −9999) in EPSG:5179 (UTM-K), 4326, 5186, 5187, 5174 or 32652 (bilinear for continuous values, nearest for classes); a `.qml` with the same name that QGIS applies when it opens the file; a QGIS colour-map file; an R script (terra, ggplot2) with the same colours and range; and the styled PNG with a world file and `.aux.xml`, which QGIS places correctly.
- **More DEM sources.** Download links for the Copernicus GLO-30 tiles under the view (the bucket does not allow direct reading from web pages); NASA Earthdata searches for SRTMGL1 and NASADEM set to the view; OpenTopography Global DEM API with your own key (read directly when the browser allows it, otherwise downloaded in a new tab); a Google Earth Engine script with a choice of SRTM, NASADEM or Copernicus GLO-30 and of the export CRS; reading the view from any web GeoTIFF/COG that allows CORS. `.zip` files with `.hgt`, `.tif` or `.asc` inside can be uploaded.
- **δ18O VPDB → VSMOW** now uses the IUPAC equation of Brand et al. (2014): 1.03092 × δ + 30.92 (was Coplen et al. 1983: 1.03091 × δ + 30.91; the difference is below 0.01‰ in the archaeological range).

## Workbench 0.7.0 (2026-12-11)

- **Citations with every result** (`workbench/py/wb_cite.py`). Each analysis returns the citation notices and the references for the methods, models and data it used; they are shown under the summary, and written to the HTML and Word reports (chapter 6), the summary text of the ZIP and a sheet of the results workbook.
  - MaxEnt results state that the Maxent program is not run (the model is re-implemented), name the papers to cite (Phillips et al. 2006; Phillips & Dudík 2008; Phillips et al. 2017) and what to report instead of a Maxent version.
  - Radiocarbon results require IntCal20 / Marine20; map results ask for data credits.
- **MixSIAR citation requirements in dietmix.** Reports and the browser app list the MixSIAR manual (doi:10.5281/zenodo.1209993), Stock et al. (2018), Moore & Semmens (2008), Parnell et al. (2013) and Stock & Semmens (2016) always, and Parnell et al. (2010), Semmens et al. (2009) and Francis et al. (2011) when the fitted models use a residual error term, random effects or a continuous effect; Ward et al. (2010) for source uncertainty.
- **Manual & citing tab** with a Korean manual (what each method does, step-by-step use of every tab, MaxEnt explained after Phillips' 2017 tutorial with a table of differences from the Maxent program, troubleshooting) and a shorter English one; `workbench/docs/references.md` is generated from `wb_cite.py` (`scripts/make_references.py`).
- **Experimental RustGIS process plug-in** (`plugins/rustgis-archaeo`): point pattern, radiocarbon SPD and MaxEnt tools that call the workbench's Python; checked against the plug-in protocol, not yet inside RustGIS.

## Workbench 0.6.0 (2026-12-09)

- **MaxEnt · SDM workbench** in the GIS tab (`js/sdm.js`, `py/wb_sdmprep.py`); the existing ④ panel is unchanged. Open it with the switch at the top of the GIS panel or `#sdm`.
  - Its own workbook: a presence sheet and any number of environmental or palaeoenvironmental sheets, edited like Excel with tabs, pasting and map picking; work is kept in the browser and can be saved as Excel.
  - ① An analysis grid matched to a DEM: terrain tiles are fetched for the extent (presences + buffer, the map view or coordinates) and resampled to the chosen resolution, or a loaded DEM is used.
  - ② Covariates on that grid:
    - elevation, slope, northness, eastness, TPI, TRI, distance to DEM streams (priority-flood filling, D8 flow accumulation), topographic wetness index, distance to the sea;
    - sheet points by IDW, ordinary kriging or nearest category, one layer per period;
    - OpenStreetMap rivers and water bodies (Overpass);
    - GeoJSON, zipped shapefiles (shpjs) and KML as polygon classes or distances;
    - GeoTIFF / ASCII climate rasters and zipped WorldClim, PaleoClim and CHELSA bundles, read only for the extent, with bio numbers and PaleoClim period codes taken from file names; an experimental cloud-optimised GeoTIFF URL reader.
  - ③ A variable list with ranges, coverage and sources; ④ presences from a sheet or the site table with a filter; ⑤ model, features, β, background size and area, cross-validation, threshold rule (10% omission, minimum presence, max sensitivity + specificity, fixed), training and projection periods, seed.
  - A **settings sheet** (key–value) fills the panels; `자동실행 = 예` runs ① to ⑥ on loading. Saving the work writes the current settings back to that sheet.
  - Results: suitability, binary and projected maps on the map and in the layout composer; GeoTIFF (EPSG:4326), ASCII grids, CSV of points with covariates and predictions, response-curve CSV, all covariates as a GeoTIFF ZIP, and the report ZIP.
- **Models** (`wb_sdm.py`): categorical variables (one-hot features; bar response curves), background within a radius of presences, the four threshold rules, a suitability map figure, presence-vs-background covariate summary, multicollinearity (VIF, |r| ≥ 0.7 pairs); projections reuse static variables.
- Example `workbench/examples/sdm_example.xlsx` (synthetic settlements and shell middens near Gimhae, Sr, geology and palaeo-temperature sheets, settings that run automatically).
- Tests for the grid, stream extraction, depression filling, IDW / kriging / category interpolation, polygon and distance rasters, GeoTIFF georeferencing, categorical MaxEnt, thresholds and projection.
- scikit-learn 1.8+ is called with `l1_ratio` instead of the deprecated `penalty`.

## Workbench 0.5.0 (2026-12-09)

- **New tab: Space & environment (GIS).** A Leaflet map with a QGIS-style layer panel (visibility, opacity, order, download) and point styling:
  - single symbol, categorised, graduated, pie charts of numeric fields, labels;
  - a site table with map picking, coordinate and Google Maps link pasting, OSM search, and KML/GeoJSON export.
- **DEMs and environmental layers** (`wb_gis.py`).
  - DEM for the current view from AWS Terrain Tiles.
  - Uploads: GeoTIFF (geotiff.js), ASCII grids and SRTM .hgt, in WGS84, Korean TM (EPSG:5185–5188, 5174), UTM-K (5179), UTM 52N or Web Mercator. Everything is resampled to a lat/lon grid (pyproj).
  - Sea masking that keeps low-lying land.
  - Guidance for NGII, NASA Earthdata and PaleoClim, and a Google Earth Engine export script for the current view.
- **Terrain.**
  - Hillshade (single or multidirectional), slope and aspect (Horn), TPI, TRI.
  - Contours with an automatic interval, a light smoothing for tracing and no 0 m line.
  - Walking-time catchments (Tobler, Dijkstra), single and cumulative viewsheds (curvature and refraction), extraction of raster values into the table.
- **Spatial statistics.** Clark–Evans nearest neighbour and Ripley's L with CSR Monte Carlo envelopes; mean centre and standard deviational ellipses by group; Gaussian kernel density; Getis–Ord Gi* hot spots; site location vs random background (KS, Mann–Whitney, 8-sector χ², Rayleigh).
- **Distribution models** (`wb_sdm.py`).
  - MaxEnt as infinitely weighted logistic regression with linear, quadratic, product and hinge features, maxnet-style L1 regularisation and cloglog output; GLM; random forest.
  - Random or spatial-block cross-validated AUC, permutation importance, response curves, ROC, and a 10%-omission threshold from cross-validated predictions.
  - Projection to other period groups (e.g. PaleoClim) with the share of novel conditions.
- **Radiocarbon** (`wb_spd.py`).
  - IntCal20 and Marine20 (ΔR) calibration with HPD ranges; binned SPDs; exponential, uniform or linear null-model Monte Carlo tests with boom/bust periods and a global p; permutation tests between groups (as in rcarbon).
- **Layout composer** (`layout.js`).
  - Pages from A5 to A3 holding map frames (tile or vector basemap, scale 1:N, graticule with labels, contour labels, attribution), legends that fit their box, scale bars, north arrows, titles and text, locator maps, charts from other tabs and images.
  - Drag, resize and arrow-key editing; export to PNG (300 dpi), PDF and editable SVG; save and load layouts.
- GIS analyses share the summary card, Word/HTML reports and ZIP downloads (vector layers included as GeoJSON).
- Example `workbench/examples/gis_example.xlsx`: synthetic sites on real terrain near Gimhae, with species counts, isotopes and synthetic 14C dates.
- Tests for slope and aspect, Mercator and Korean TM resampling, Tobler speeds, viewshed blocking, point patterns, Gi*, contours, MaxEnt and calibration. `scikit-learn` added to `requirements.txt`.

## Workbench 0.4.0 (2026-12-09)

- **Data table in the Statistics tab.** Loaded Excel data appear in an editable table and the analysis uses this table; edits re-run the profile and recommendations and keep the current choices.
  - Each column has a role selector (analysis variable or a condition such as period, sex, species) that stays in sync with the options panel.
  - "Add element" adds condition or measurement columns suited to the sample type.
  - "Calculated column" makes a column from two columns or a column and a number (+ − × ÷); the new column is selected as a variable.
  - Common values (sex, pathology, age class, period, …) are offered as suggestions while typing.
  - "New empty table" uses a template for the current sample type.
- **Summaries.** Every analysis returns a methods paragraph and a list of main results (Korean or English) built from the result tables (`wb_report.py`).
  - Methods: tests, effect sizes, post hoc tests, α, software.
  - Results: statistics, df, p, effect sizes, significant pairs.
  - The summary is shown at the top of the results and can be copied.
- **Reports and downloads.**
  - Word report (.docx, A4, figures and tables), standalone HTML report, print / save as PDF.
  - A ZIP of everything: reports, summary text, results workbook with a summary sheet, input data, figures as SVG and 300-dpi PNG, and for isoscapes the grid, point, KML and GeoJSON files.
  - JSZip 3.10.1 is loaded from cdnjs only when a Word report or ZIP is requested.
- Isoscape download file names keep Korean characters.

## Workbench 0.3.0 (2026-12-09)

- **Data table in the Isoscape tab.** Loaded Excel data appear in an editable table, and the analysis uses this table, so data can also be entered without Excel.
  - Edit cells, paste blocks copied from Excel, add or delete rows and columns, rename columns.
  - Save as Excel or CSV. The draft is kept in the browser (localStorage) and can be restored on the next visit.
  - The analysis options follow the table's columns and keep the current choices.
- **Adding locations.**
  - "Pick on map": clicking the map writes latitude and longitude into the selected empty row or a new row (or into the GPS column when that mode is chosen).
  - Entered points are shown as draggable markers; dragging updates the coordinates, and each marker links to Google Maps and Google Earth.
  - A paste box reads decimal or degrees-minutes-seconds coordinates, Google Maps URLs (place pin or view centre) and OpenStreetMap URLs.
  - Site and place-name search uses OpenStreetMap Nominatim.
- Esri World Imagery added as a satellite base map.
- Fix: elements with the `hidden` attribute were still shown when their class set a display value (for example, the latitude/longitude and GPS inputs at the same time).

## Workbench 0.2.0 (2026-12-09)

- **Statistics: sample types and conditions.**
  - Choose the sample type (human, animal, plant, water, organic matter, other). It is detected from the material column, the sheet name and the columns.
  - Map condition columns for each type, e.g. site, region, absolute date, period, culture, sex, age and pathology for humans; species, subspecies, sex, age, domestic/wild and element for animals.
  - Up to three row filters.
- **Statistics: more analyses to choose from.**
  - Group comparisons for several conditions at once, with post hoc tests.
  - Two-way ANOVA (Type II, interaction plot); cross-tabulation (χ², Fisher, Cramér's V).
  - Regression and Spearman on a continuous condition (date, age, depth, altitude).
  - Isotopic niche areas (SEA, SEAc, TA) and SEAc overlap; outlier check.
  - Collagen C:N screening; Δ13C carbonate − collagen; meteoric water line and d-excess; C3/C4 classes.
- **Recommended analyses.** Loading data runs a profile (`wb_profile.py`) that recommends analyses with reasons, based on sample type, mapped conditions, group sizes, normality, crossed vs nested factors and available isotopes. The recommendations are pre-set in the form.
- **Isoscapes: isotope and material.** Choose δ18O water/carbonate/phosphate, δ13C collagen/carbonate, δ15N, δ34S, δ2H or 87Sr/86Sr; they are detected from column names such as `d13C_콜라겐`, `d18O_탄산염_VPDB`. Each comes with interpretation notes.
- **Isoscapes: conversions.** VPDB→VSMOW (Coplen et al. 1983); carbonate→drinking water (Chenery et al. 2012); phosphate→drinking water (Daux et al. 2008).
- **Isoscapes: GPS input.** Latitude/longitude columns, one GPS column ("lat, lon" as copied from Google Maps) or degrees-minutes-seconds text; swapped latitude and longitude are detected.
- **New example workbooks.**
  - `stats_example.xlsx`: synthetic sheets for every sample type, plus the published human collagen data.
  - `isoscape_example.xlsx`: synthetic collagen, enamel carbonate and precipitation sheets in three coordinate formats, a GPS guide and a blank template.
- Isotope labels now show the material, e.g. δ¹³C 콜라겐 (‰), δ¹⁸O carbonate (‰ VPDB).

## Workbench 0.1.0 (2026-12-09)

- **Archaeo-Science Workbench (`workbench/`), phase 1.** The dietmix engine itself is unchanged (0.4.0). A second browser app at https://rlawlsdn2456.github.io/dietmix/workbench/, in Korean and English, with analyses in Python inside the browser (Pyodide 0.27.7).
  - **Statistics tab.** Descriptive statistics with Shapiro–Wilk; Levene; Student and Welch t (Hedges g), Mann–Whitney (rank-biserial r); one-way and Welch ANOVA (η²), Kruskal–Wallis (ε²) with Games–Howell and Dunn–Holm post-hoc tests; Pearson/Spearman correlation with Holm correction; PCA with biplot and scree plot; scatter plots with 95% ellipses; box plots.
  - **Isoscape tab.** Ordinary and universal kriging and IDW; variograms fitted by Cressie weighted least squares with permutation envelopes; Moran's I on values and on cross-validation residuals; leave-one-out cross-validation (closed form for kriging) comparing all methods; hull or land masks. Results go on a Leaflet map (OpenStreetMap, OpenTopoMap, optional VWorld key), with Google Earth links for points, and can be exported as Esri ASCII grids with a WGS84 `.prj` for QGIS, CSV, KML and GeoJSON.
  - Figures download as SVG (editable text), PNG at 300 dpi and PDF; tables as CSV or one Excel workbook.
  - **Data registry.** `workbench/registry/index.json` lists data sets with published sources, and the new issue form (`.github/ISSUE_TEMPLATE/dataset.yml`) is how to submit one.
  - Example workbooks: `workbench/examples/stats_example.xlsx` (published human collagen data) and `workbench/examples/isoscape_example.xlsx` (synthetic).
  - Tests: `tests/test_workbench.py` (Welch/Games–Howell identities, Dunn–Holm, kriging LOOCV against refitting, Moran's I, variogram recovery, end-to-end runs).

## 0.4.0 (2026-11-20)

- **Validated against R MixSIAR 3.1.12 (JAGS 4.3.2).** Five models are fitted with identical inputs in MixSIAR, the dietmix Python engine and the dietmix browser engine: four MixSIAR example datasets (killer whale, Palmyra, lake, geese) and one archaeological model (Primorye coastal humans). Scripts and result tables are in `validation/`.
- **Three model details now match MixSIAR's `write_JAGS_model` exactly.** The comparison found them by reading the JAGS models MixSIAR writes.
  - **Continuous covariate.** The slope prior is now N(0, variance 1000) (`dnorm(0, .001)`); it was N(0, 1).
  - **Residual-only error (`resid`).** The model is now a multivariate normal with a full precision matrix and a Wishart(I, n.iso + 1) prior on the per-mil scale (`dwish(I, n.iso+1)`), so it estimates the correlation between isotopes. It was independent per-isotope precisions with Gamma(0.001, 0.001) priors.
  - **Concentration-dependent models.** The process variance now uses p² (MixSIAR `p2`); it used the concentration-weighted proportions.

  Models with `resid*process` or `process` error and no continuous covariate are unchanged.
- **NUTS for every model.** Concentration-dependent models used an adaptive Metropolis sampler that mixed poorly on the geese example (ESS 16–50 of 3,000). Both engines now have the analytic gradient of the concentration-weighted mean, so these models also use NUTS (R̂ 1.03 at `normal`, where JAGS reaches 1.18). A new test checks that the Python and browser engines give the same log posterior and gradient for every error structure.
- **Prior and posterior densities.** The prior/posterior plots now show a density axis, and the density values themselves are exported: a `사전사후_밀도` sheet in the results workbook (analysis, level, source, x, Dirichlet-marginal Beta prior density, posterior reflected-KDE density on a 121-point grid) and a `density` block per analysis in the JSON summary.
- **Python engine included.** `scripts/dietmix` (NumPy NUTS sampler, the same model as the browser engine) and the command-line runner `scripts/run_diet_analysis.py`, so analyses can be scripted and the browser results reproduced.
- **Public web app.** dietmix is published with GitHub Pages at https://rlawlsdn2456.github.io/dietmix/. It needs no sign-up and runs on phones too.
  - The app now has an "이용 안내와 라이선스" section and a header bar with links to the source, the offline download and the terms of use.
  - The page has description and Open Graph tags, so shared links show a title and summary.
  - `docs/qr-dietmix.png`/`.svg` is a QR code for the site, and `docs/dietmix-share-card.png` is a printable card. `TERMS.md` gives the terms of use in Korean and English.
- `index.html` no longer opens with a preloaded data set. The built-in synthetic example and the input template are still available in the app, and `examples/` holds the Primorye–Korea workbook.
- Tests (`tests/test_dietmix.py`) and a GitHub Actions workflow that runs them and checks that `index.html` matches `browser/src`.

## 0.3.0 (2026-11-19)

- First stand-alone release of the browser app (`index.html`) and engine (`engine/dietmix-engine.js`).
