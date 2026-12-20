# Archaeo-Science Workbench — manual

Version 0.7.0 · https://rlawlsdn2456.github.io/dietmix/workbench/

The full manual is in Korean (switch the language at the top right). This page gives the citation requirements and a short guide in English; the reference list follows below.

## 1. What you must cite

> **Results of this workbench that are published must cite the following.** Each result carries its own list under "How to cite, and references for this result", in chapter 6 of the HTML / Word report, in the summary file of the ZIP and in the "References" sheet of the results workbook.

### 1.1 The workbench

Kim J (2026) Archaeo-Science Workbench, version 0.7.0. https://rlawlsdn2456.github.io/dietmix/workbench/ (MIT). Give the version and the access date.

### 1.2 MixSIAR (diet tab)

dietmix **re-implements the MixSIAR model structure** and contains no MixSIAR code. As the MixSIAR authors request, cite the manual and the papers for the options you used.

| When | Cite |
|---|---|
| always (manual) | Stock BC, Semmens BX (2016) MixSIAR GUI User Manual. Version 3.1. https://github.com/brianstock/MixSIAR. doi:10.5281/zenodo.1209993 |
| always (framework) | Stock BC, Jackson AL, Ward EJ, Parnell AC, Phillips DL, Semmens BX (2018) PeerJ 6:e5096 |
| primary citation for Bayesian mixing models | Moore JW, Semmens BX (2008) Ecology Letters 11:470–480 |
| residual error term | Parnell AC, Inger R, Bearhop S, Jackson AL (2010) PLoS ONE 5:e9672 |
| hierarchical structure / random effects | Semmens BX, Ward EJ, Moore JW, Darimont CT (2009) PLoS ONE 4:e6187 |
| continuous effects | Francis TB et al. (2011) Ecology Letters 14:364–372 |
| source fitting | Ward EJ, Semmens BX, Schindler DE (2010) Environ. Sci. Technol. 44:4645–4650 |
| the math | Parnell AC et al. (2013) Environmetrics 24:387–399 |
| error structures | Stock BC, Semmens BX (2016) Ecology 97:2562–2569 |

### 1.3 MaxEnt

The workbench **does not run the Maxent program (maxent.jar)**. It re-implements the Maxent model as a weighted presence–background logistic regression (Fithian & Hastie 2013; Renner & Warton 2013; the maxnet formulation of Phillips et al. 2017).

- Cite Phillips, Anderson & Schapire (2006) *Ecological Modelling* 190:231–259; Phillips & Dudík (2008) *Ecography* 31:161–175; Phillips, Anderson, Dudík, Schapire & Blair (2017) *Ecography* 40:887–893.
- Report **this workbench's version** and settings (feature classes, regularisation multiplier β, background size and area, cloglog output, cross-validation, threshold rule, variables and resolution), not a Maxent version.
- Usage follows Phillips SJ (2017) A Brief Tutorial on Maxent, http://biodiversityinformatics.amnh.org/open_source/maxent/.

### 1.4 Radiocarbon

Cite IntCal20 (Reimer et al. 2020) and, for marine samples, Marine20 (Heaton et al. 2020); for SPDs, Shennan et al. (2013), Timpson et al. (2014) and Crema & Bevan (2021).

### 1.5 Data credits

Credit map tiles (© OpenStreetMap contributors, OpenTopoMap, Esri), the DEM (Terrain Tiles; SRTM) and climate layers (PaleoClim, WorldClim, CHELSA) in figure captions.

## 2. Quick guide

| Tab | Steps |
|---|---|
| Statistics | load data → choose the sample type → check column roles → read the recommended analyses → choose variables and groups → run |
| Isoscapes | load points → choose isotope and material → choose kriging or IDW, grid and mask → make the map → export ASCII grid / KML / GeoJSON |
| Diet | open dietmix → upload the workbook (consumers, sources, TDF) → check the mixing polygon → choose the model → run → cite the MixSIAR papers listed in the report |
| GIS | get the DEM for the view → terrain, catchments, viewsheds → spatial statistics → SDM → SPD → layout editor |
| MaxEnt · SDM workbench | "Load the example → run automatically", or: sheets (presences, environment) → ① grid → ② variables → ③ choose variables → ④ presences → ⑤ settings → ⑥ run → download GeoTIFF / ASC / CSV / ZIP |

## 3. Reading MaxEnt results (after Phillips 2017)

- The cloglog output (0–1) is a relative suitability; it is about 0.63 at typical presences and is not a probability of presence.
- The regularisation multiplier β (default 1) controls how closely the model follows the presences: smaller values fit tighter and can overfit.
- AUC is the probability that a presence scores higher than a random background point; it tends to be high for narrow ranges, which does not mean a better model. Spatial-block cross-validation is the default here.
- Variable importance and response curves are hard to interpret when variables are correlated: check the VIF and |r| ≥ 0.7 tables and keep one variable of a correlated pair.
- A projection to another period is unreliable where conditions are outside the training range; the share of such cells is reported.
- Differences from the Maxent program: fitting by weighted logistic regression, maxnet-style regularisation, no threshold features or automatic feature selection, permutation importance instead of percent contribution and jackknife, no clamping.

## 3a. Isotope–spatial recipes (R1–R9) and the Code tab

The GIS tab's "⑥ Isotope–spatial recipes": R1 Moran's I, LISA (Anselin 1995) and Gi* with Benjamini–Hochberg FDR on covariate residuals; R2 IDW, ordinary kriging, regression kriging (Hengl et al. 2007) and random forest (Hengl et al. 2018) with mean and SD rasters and block cross-validated RMSE (Roberts et al. 2017; Valavi et al. 2019); R4 posterior surfaces (Wunder 2010; assignR structure, Ma et al. 2020), top-area share and a QA curve — areas where values fit, not origins; R5 delta method; R7 sea-level scenarios; R8 cosine fits in the T12 columns (Balasse et al. 2012); R9 integration; a raster calculator. MaxEnt/SDM gained automatic feature classes, OR10, the continuous Boyce index (Hirzel et al. 2006), MESS maps (Elith et al. 2010) and a features × β tuning table (as in ENMeval). These re-implement the methods, not the R packages' code.

The Code tab runs Python in the workbench engine (`T`, `RASTERS`, `show`, `grid`, `add_raster`, `pts`, `recipe`) and R through webR 0.6.1 (`/data/*.csv`, `/data/forms/`, `/data/rasters/*.tif`; GeoTIFFs written to `/out` return to the map). Some packages are not built for webR; then run the downloaded script in desktop R. Nothing leaves the browser.

## 4. Programs and plug-ins

- The analysis code in `workbench/py` runs in ordinary Python.
- `plugins/rustgis-archaeo` is an experimental RustGIS process plug-in (point pattern, radiocarbon SPD, MaxEnt) for the RustGIS desktop app and command line.
- A Rust rewrite was checked and is not needed: a test port of the heaviest step (DEM hydrology) gave identical results about 20 times faster, but statistics, Bayesian models and interpolation are better kept on the Python libraries. For large data and fine map editing, open the exported GeoTIFF / GeoJSON / CSV in QGIS or RustGIS.

## 5. Licence

MIT. The workbench contains no code of MixSIAR, Maxent, QGIS plug-ins, elapid, maxnet or rcarbon; the methods are implemented from their published descriptions. See `THIRD_PARTY_NOTICES.md`.
