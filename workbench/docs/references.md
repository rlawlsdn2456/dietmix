# 참고문헌 · References

워크벤치 0.11.0이 쓰는 모형·프로그램·방법·자료의 문헌입니다. 이 파일은 `workbench/py/wb_cite.py`에서 자동으로 만듭니다(`python scripts/make_references.py`).

## 인용 안내 · Citation notices

- MixSIAR 인용 안내: 식단(MixSIAR) 탭의 dietmix는 MixSIAR의 모형 구조를 독립적으로 다시 구현한 것으로 MixSIAR 코드를 포함하지 않습니다. MixSIAR 저자들의 요청에 따라 결과를 발표할 때 MixSIAR 매뉴얼(Stock & Semmens 2016, doi:10.5281/zenodo.1209993)과 Stock et al. (2018), 그리고 사용한 옵션에 해당하는 문헌(잔차 오차: Parnell et al. 2010; 무작위효과: Semmens et al. 2009; 연속 효과: Francis et al. 2011; 식이원 적합: Ward et al. 2010; 수학: Parnell et al. 2013; 오차 구조: Stock & Semmens 2016; 1차 인용: Moore & Semmens 2008)을 반드시 인용하십시오.
  - Citing MixSIAR: dietmix (the diet tab) re-implements the MixSIAR model structure and contains no MixSIAR code. As the MixSIAR authors request, cite the MixSIAR manual (Stock & Semmens 2016, doi:10.5281/zenodo.1209993) and Stock et al. (2018), plus the papers for the options used (residual error: Parnell et al. 2010; random effects: Semmens et al. 2009; continuous effects: Francis et al. 2011; source fitting: Ward et al. 2010; the math: Parnell et al. 2013; error structures: Stock & Semmens 2016; primary citation: Moore & Semmens 2008).
- MaxEnt 인용 안내: 이 결과는 Maxent 프로그램(maxent.jar)을 실행한 것이 아니라, Maxent의 모형을 출현-배경 가중 로지스틱 회귀(비균질 포아송 점과정과 동등; Fithian & Hastie 2013; Renner & Warton 2013; Phillips et al. 2017의 maxnet 정식화)로 독립 구현한 것입니다. 발표할 때는 Maxent 원 논문(Phillips, Anderson & Schapire 2006; Phillips & Dudík 2008; Phillips et al. 2017)을 인용하고, 방법에는 'Maxent 버전'이 아니라 이 워크벤치의 버전과 설정(특성 종류, 정칙화 배수 β, 배경 지점 수와 영역, 출력 cloglog, 교차검증 방식, 기준값 규칙)을 적으십시오. Maxent 프로그램의 결과와 수치가 완전히 같지는 않습니다(특성 선택 기본값, 정칙화 계수표, 변수 기여도 계산이 다름).
  - Citing MaxEnt: this result does not come from the Maxent program (maxent.jar). The Maxent model was re-implemented as an infinitely weighted presence–background logistic regression (equivalent to an inhomogeneous Poisson point process; Fithian & Hastie 2013; Renner & Warton 2013; the maxnet formulation of Phillips et al. 2017). When publishing, cite the Maxent papers (Phillips, Anderson & Schapire 2006; Phillips & Dudík 2008; Phillips et al. 2017) and report this workbench's version and settings (feature classes, regularisation multiplier β, number and area of background points, cloglog output, cross-validation, threshold rule) rather than a Maxent version. Numbers are not identical to the Maxent program (feature defaults, regularisation table and variable contributions differ).
- 보정곡선 인용: 방사성탄소 보정 결과에는 IntCal20(Reimer et al. 2020)과, 해양 곡선을 썼다면 Marine20(Heaton et al. 2020)을 반드시 인용하십시오. 곡선 자료는 IntCal 작업단이 공개한 파일을 그대로 씁니다.
  - Calibration curves: results that use radiocarbon calibration must cite IntCal20 (Reimer et al. 2020) and, when the marine curve is used, Marine20 (Heaton et al. 2020). The curve files are those released by the IntCal Working Group.
- 자료원 표기: 지도 타일·DEM·수계·기후 자료를 그림에 쓰면 해당 자료원(예: © OpenStreetMap contributors, Terrain Tiles/SRTM, PaleoClim·WorldClim·CHELSA)을 도판 설명에 적으십시오.
  - Data credits: figures that show map tiles, DEMs, water features or climate layers must credit their sources (e.g. © OpenStreetMap contributors, Terrain Tiles / SRTM, PaleoClim, WorldClim, CHELSA) in the caption.

## 프로그램과 계산 라이브러리 · Software and libraries

- Kim J (2026) Archaeo-Science Workbench (고고 자연과학 워크벤치), version 0.11.0. https://rlawlsdn2456.github.io/dietmix/workbench/ (source: https://github.com/rlawlsdn2456/dietmix). MIT License.
- The Pyodide development team (2021–) Pyodide: Python in the browser with WebAssembly. https://pyodide.org. doi:10.5281/zenodo.5156931.
- Harris CR, Millman KJ, van der Walt SJ, et al. (2020) Array programming with NumPy. Nature 585:357–362.
- Virtanen P, Gommers R, Oliphant TE, et al. (2020) SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature Methods 17:261–272.
- McKinney W (2010) Data structures for statistical computing in Python. Proc. 9th Python in Science Conference, 56–61.
- Hunter JD (2007) Matplotlib: a 2D graphics environment. Computing in Science & Engineering 9(3):90–95.
- Pedregosa F, Varoquaux G, Gramfort A, et al. (2011) Scikit-learn: machine learning in Python. Journal of Machine Learning Research 12:2825–2830.
- PROJ contributors (2024) PROJ coordinate transformation software library. Open Source Geospatial Foundation. doi:10.5281/zenodo.5884394 (through pyproj).
- Agafonkin V and contributors. Leaflet: a JavaScript library for interactive maps. https://leafletjs.com (BSD-2-Clause).

## MixSIAR (식단 탭) — 반드시 인용 · MixSIAR (diet tab) — must be cited

- Stock BC, Semmens BX (2016) MixSIAR GUI User Manual. Version 3.1. https://github.com/brianstock/MixSIAR. doi:10.5281/zenodo.1209993. — MixSIAR 결과를 쓸 때 항상 (매뉴얼)
- Stock BC, Jackson AL, Ward EJ, Parnell AC, Phillips DL, Semmens BX (2018) Analyzing mixing systems using a new generation of Bayesian tracer mixing models. PeerJ 6:e5096. https://doi.org/10.7717/peerj.5096 — MixSIAR 모형 틀
- Moore JW, Semmens BX (2008) Incorporating uncertainty and prior information into stable isotope mixing models. Ecology Letters 11:470–480. — 베이지안 혼합모형의 1차 인용 (MixSIR)
- Parnell AC, Inger R, Bearhop S, Jackson AL (2010) Source partitioning using stable isotopes: coping with too much variation. PLoS ONE 5:e9672. — 잔차 오차항을 쓸 때 (SIAR)
- Semmens BX, Ward EJ, Moore JW, Darimont CT (2009) Quantifying inter- and intra-population niche variability using hierarchical Bayesian stable isotope mixing models. PLoS ONE 4:e6187. — 위계 구조·무작위효과를 쓸 때
- Francis TB, Schindler DE, Holtgrieve GW, Larson ER, Scheuerell MD, Semmens BX, Ward EJ (2011) Habitat structure determines resource use by zooplankton in temperate lakes. Ecology Letters 14:364–372. — 연속 효과를 쓸 때
- Ward EJ, Semmens BX, Schindler DE (2010) Including source uncertainty and prior information in the analysis of stable isotope mixing models. Environmental Science & Technology 44:4645–4650. — 식이원 적합(식이원 불확실성)을 쓸 때
- Parnell AC, Phillips DL, Bearhop S, Semmens BX, Ward EJ, Moore JW, Jackson AL, Grey J, Kelley DJ, Inger R (2013) Bayesian stable isotope mixing models. Environmetrics 24:387–399. — 모형의 수학적 기술
- Stock BC, Semmens BX (2016) Unifying error structures in commonly used biotracer mixing models. Ecology 97:2562–2569. — 오차 구조(과정 / 잔차 / 과정×잔차)의 설명

## MaxEnt·분포 모형 — 반드시 인용 · MaxEnt and distribution models — must be cited

- Phillips SJ, Anderson RP, Schapire RE (2006) Maximum entropy modeling of species geographic distributions. Ecological Modelling 190:231–259.
- Phillips SJ, Dudík M (2008) Modeling of species distributions with Maxent: new extensions and a comprehensive evaluation. Ecography 31:161–175.
- Phillips SJ, Anderson RP, Dudík M, Schapire RE, Blair ME (2017) Opening the black box: an open-source release of Maxent. Ecography 40:887–893.
- Phillips SJ (2017) A Brief Tutorial on Maxent. Available from url: http://biodiversityinformatics.amnh.org/open_source/maxent/.
- Phillips SJ, Dudík M, Schapire RE. Maxent software for modeling species niches and distributions (Version 3.4.1). Available from url: http://biodiversityinformatics.amnh.org/open_source/maxent/. [not used by the workbench; cited as the program whose model is re-implemented]
- Fithian W, Hastie T (2013) Finite-sample equivalence in statistical models for presence-only data. Annals of Applied Statistics 7:1917–1939.
- Renner IW, Warton DI (2013) Equivalence of MAXENT and Poisson point process models for species distribution modeling in ecology. Biometrics 69:274–281.
- Elith J, Phillips SJ, Hastie T, Dudík M, Chee YE, Yates CJ (2011) A statistical explanation of MaxEnt for ecologists. Diversity and Distributions 17:43–57.
- Merow C, Smith MJ, Silander JA (2013) A practical guide to MaxEnt for modeling species' distributions: what it does, and why inputs and settings matter. Ecography 36:1058–1069.
- Fielding AH, Bell JF (1997) A review of methods for the assessment of prediction errors in conservation presence/absence models. Environmental Conservation 24:38–49.
- Liu C, White M, Newell G (2013) Selecting thresholds for the prediction of species occurrence with presence-only data. Journal of Biogeography 40:778–789.
- Roberts DR, Bahn V, Ciuti S, et al. (2017) Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. Ecography 40:913–929.
- Elith J, Kearney M, Phillips S (2010) The art of modelling range-shifting species. Methods in Ecology and Evolution 1:330–342. (novel conditions, MESS)
- Dormann CF, Elith J, Bacher S, et al. (2013) Collinearity: a review of methods to deal with it and a simulation study evaluating their performance. Ecography 36:27–46.
- McCullagh P, Nelder JA (1989) Generalized Linear Models, 2nd ed. Chapman & Hall.
- Breiman L (2001) Random forests. Machine Learning 45:5–32.
- Hirzel AH, Le Lay G, Helfer V, Randin C, Guisan A (2006) Evaluating the ability of habitat suitability models to predict species presences. Ecological Modelling 199:142–152.
- Muscarella R, Galante PJ, Soley-Guardia M, et al. (2014) ENMeval: an R package for conducting spatially independent evaluations and estimating optimal model complexity for Maxent ecological niche models. Methods in Ecology and Evolution 5:1198–1205.
- Kass JM, Muscarella R, Galante PJ, et al. (2021) ENMeval 2.0: redesigned for customizable and reproducible modeling of species' niches and distributions. Methods in Ecology and Evolution 12:1602–1608.
- Valavi R, Elith J, Lahoz-Monfort JJ, Guillera-Arroita G (2019) blockCV: an R package for generating spatially or environmentally separated folds for k-fold cross-validation of species distribution models. Methods in Ecology and Evolution 10:225–232.

## 방사성탄소 보정·SPD · Radiocarbon calibration and SPD

- Reimer PJ, Austin WEN, Bard E, et al. (2020) The IntCal20 Northern Hemisphere radiocarbon age calibration curve (0–55 cal kBP). Radiocarbon 62:725–757.
- Heaton TJ, Köhler P, Butzin M, et al. (2020) Marine20 — the marine radiocarbon age calibration curve (0–55,000 cal BP). Radiocarbon 62:779–820.
- Bronk Ramsey C (2009) Bayesian analysis of radiocarbon dates. Radiocarbon 51:337–360.
- Shennan S, Downey SS, Timpson A, et al. (2013) Regional population collapse followed initial agriculture booms in mid-Holocene Europe. Nature Communications 4:2486.
- Timpson A, Colledge S, Crema E, et al. (2014) Reconstructing regional population fluctuations in the European Neolithic using radiocarbon dates: a new case-study using an improved method. Journal of Archaeological Science 52:549–557.
- Crema ER, Habu J, Kobayashi K, Madella M (2016) Summed probability distribution of 14C dates suggests regional divergences in the population dynamics of the Jomon period in eastern Japan. PLoS ONE 11:e0154809.
- Crema ER, Bevan A (2021) Inference from large sets of radiocarbon dates: software and methods. Radiocarbon 63:23–39. (rcarbon)

## 통계·동위원소 · Statistics and isotopes

- Shapiro SS, Wilk MB (1965) An analysis of variance test for normality (complete samples). Biometrika 52:591–611.
- Brown MB, Forsythe AB (1974) Robust tests for the equality of variances. Journal of the American Statistical Association 69:364–367.
- Welch BL (1951) On the comparison of several mean values: an alternative approach. Biometrika 38:330–336.
- Kruskal WH, Wallis WA (1952) Use of ranks in one-criterion variance analysis. Journal of the American Statistical Association 47:583–621.
- Mann HB, Whitney DR (1947) On a test of whether one of two random variables is stochastically larger than the other. Annals of Mathematical Statistics 18:50–60.
- Games PA, Howell JF (1976) Pairwise multiple comparison procedures with unequal n's and/or variances: a Monte Carlo study. Journal of Educational Statistics 1:113–125.
- Dunn OJ (1964) Multiple comparisons using rank sums. Technometrics 6:241–252.
- Holm S (1979) A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics 6:65–70.
- Hedges LV (1981) Distribution theory for Glass's estimator of effect size and related estimators. Journal of Educational Statistics 6:107–128. (Hedges' g)
- Cramér H (1946) Mathematical Methods of Statistics. Princeton University Press. (Cramér's V)
- Jolliffe IT (2002) Principal Component Analysis, 2nd ed. Springer.
- Jackson AL, Inger R, Parnell AC, Bearhop S (2011) Comparing isotopic niche widths among and within communities: SIBER – Stable Isotope Bayesian Ellipses in R. Journal of Animal Ecology 80:595–602.
- Layman CA, Arrington DA, Montaña CG, Post DM (2007) Can stable isotope ratios provide for community-wide measures of trophic structure? Ecology 88:42–48.
- Tukey JW (1977) Exploratory Data Analysis. Addison-Wesley. (1.5 × IQR rule)
- DeNiro MJ (1985) Postmortem preservation and alteration of in vivo bone collagen isotope ratios in relation to palaeodietary reconstruction. Nature 317:806–809.
- Ambrose SH (1990) Preparation and characterization of bone and tooth collagen for isotopic analysis. Journal of Archaeological Science 17:431–451.
- van Klinken GJ (1999) Bone collagen quality indicators for palaeodietary and radiocarbon measurements. Journal of Archaeological Science 26:687–695.
- Lee-Thorp JA, Sealy JC, van der Merwe NJ (1989) Stable carbon isotope ratio differences between bone collagen and bone apatite, and their relationship to diet. Journal of Archaeological Science 16:585–599.
- Craig H (1961) Isotopic variations in meteoric waters. Science 133:1702–1703.
- Dansgaard W (1964) Stable isotopes in precipitation. Tellus 16:436–468.
- O'Leary MH (1988) Carbon isotopes in photosynthesis. BioScience 38:328–336.

## 아이소스케이프 · Isoscapes

- Bowen GJ (2010) Isoscapes: spatial pattern in isotopic biogeochemistry. Annual Review of Earth and Planetary Sciences 38:161–187.
- West JB, Bowen GJ, Dawson TE, Tu KP (eds) (2010) Isoscapes: Understanding Movement, Pattern, and Process on Earth through Isotope Mapping. Springer.
- Matheron G (1963) Principles of geostatistics. Economic Geology 58:1246–1266.
- Cressie NAC (1993) Statistics for Spatial Data, revised ed. Wiley.
- Shepard D (1968) A two-dimensional interpolation function for irregularly-spaced data. Proc. 23rd ACM National Conference, 517–524.
- Moran PAP (1950) Notes on continuous stochastic phenomena. Biometrika 37:17–23.
- Bataille CP, Crowley BE, Wooller MJ, Bowen GJ (2020) Advances in global bioavailable strontium isoscapes. Palaeogeography, Palaeoclimatology, Palaeoecology 555:109849.
- Brand WA, Coplen TB, Vogl J, Rosner M, Prohaska T (2014) Assessment of international reference materials for isotope-ratio analysis (IUPAC Technical Report). Pure and Applied Chemistry 86:425–467. doi:10.1515/pac-2013-1023
- Chenery CA, Pashley V, Lamb AL, Sloane HJ, Evans JA (2012) The oxygen isotope relationship between the phosphate and structural carbonate fractions of human bioapatite. Rapid Communications in Mass Spectrometry 26:309–319.
- Daux V, Lécuyer C, Héran M-A, et al. (2008) Oxygen isotope fractionation between human phosphate and water revisited. Journal of Human Evolution 55:1138–1147.
- Hengl T, Heuvelink GBM, Rossiter DG (2007) About regression-kriging: from equations to case studies. Computers & Geosciences 33:1301–1315.
- Hengl T, Nussbaum M, Wright MN, Heuvelink GBM, Gräler B (2018) Random forest as a generic framework for predictive modeling of spatial and spatio-temporal variables. PeerJ 6:e5518.
- Wunder MB (2010) Using isoscapes to model probability surfaces for determining geographic origins. In: West JB, Bowen GJ, Dawson TE, Tu KP (eds) Isoscapes. Springer, Dordrecht, pp 251–270.
- Ma C, Vander Zanden HB, Wunder MB, Bowen GJ (2020) assignR: an R package for isotope-based geographic assignment. Methods in Ecology and Evolution 11:996–1001.
- Courtiol A, Rousset F (2017) Modelling isoscapes using mixed models. bioRxiv 207662. doi:10.1101/207662
- Courtiol A, Rousset F, Rohwäder M-S, Soto DX, Lehnert LS, Voigt CC, Hobson KA, Wassenaar LI, Kramer-Schadt S (2019) Isoscape computation and inference of spatial origins with mixed models using the R package IsoriX. In: Hobson KA, Wassenaar LI (eds) Tracking Animal Migration with Stable Isotopes, 2nd edn. Academic Press, London, pp 207–236. doi:10.1016/B978-0-12-814723-8.00009-X
- Courtiol A, Rousset F, Kramer-Schadt S. IsoriX: isoscape computation and inference of spatial origins using mixed models (R package). https://CRAN.R-project.org/package=IsoriX ; https://courtiol.r-universe.dev/IsoriX
- Rousset F, Ferdy J-B (2014) Testing environmental and genetic effects in the presence of spatial autocorrelation. Ecography 37:781–790.
- Fisher RA (1925) Statistical Methods for Research Workers. Oliver and Boyd, Edinburgh.
- Pollard AM, Pellegrini M, Lee-Thorp JA (2011) Technical note: some observations on the conversion of dental enamel δ18Op values to δ18Ow to determine human mobility. American Journal of Physical Anthropology 145:499–504.
- Balasse M, Obein G, Ughetto-Monfrin J, Mainland I (2012) Investigating seasonality and season of birth in past herds: a reference set of sheep enamel stable oxygen isotope ratios. Archaeometry 54:349–368.
- Passey BH, Cerling TE (2002) Tooth enamel mineralization in ungulates: implications for recovering a primary isotopic time-series. Geochimica et Cosmochimica Acta 66:3225–3234.
- Ramirez-Villegas J, Jarvis A (2010) Downscaling global circulation model outputs: the delta method. Decision and Policy Analysis Working Paper 1. CIAT, Cali.

## 지형·공간통계 · Terrain and spatial statistics

- Horn BKP (1981) Hill shading and the reflectance map. Proceedings of the IEEE 69:14–47.
- Weiss AD (2001) Topographic position and landforms analysis. Poster, ESRI International User Conference, San Diego.
- Riley SJ, DeGloria SD, Elliot R (1999) A terrain ruggedness index that quantifies topographic heterogeneity. Intermountain Journal of Sciences 5:23–27.
- Tobler W (1993) Three presentations on geographical analysis and modeling: non-isotropic geographic modeling. NCGIA Technical Report 93-1.
- Dijkstra EW (1959) A note on two problems in connexion with graphs. Numerische Mathematik 1:269–271.
- Wheatley D (1995) Cumulative viewshed analysis: a GIS-based method for investigating intervisibility, and its archaeological application. In: Lock G, Stančič Z (eds) Archaeology and Geographical Information Systems. Taylor & Francis, 171–185.
- Conolly J, Lake M (2006) Geographical Information Systems in Archaeology. Cambridge University Press.
- Clark PJ, Evans FC (1954) Distance to nearest neighbor as a measure of spatial relationships in populations. Ecology 35:445–453.
- Ripley BD (1976) The second-order analysis of stationary point processes. Journal of Applied Probability 13:255–266.
- Besag J (1977) Contribution to the discussion of Dr Ripley's paper. Journal of the Royal Statistical Society B 39:193–195. (L function)
- Lefever DW (1926) Measuring geographic concentration by means of the standard deviational ellipse. American Journal of Sociology 32:88–94.
- Silverman BW (1986) Density Estimation for Statistics and Data Analysis. Chapman & Hall.
- Scott DW (1992) Multivariate Density Estimation: Theory, Practice, and Visualization. Wiley.
- Getis A, Ord JK (1992) The analysis of spatial association by use of distance statistics. Geographical Analysis 24:189–206.
- Ord JK, Getis A (1995) Local spatial autocorrelation statistics: distributional issues and an application. Geographical Analysis 27:286–306.
- Anselin L (1995) Local indicators of spatial association—LISA. Geographical Analysis 27:93–115.
- Benjamini Y, Hochberg Y (1995) Controlling the false discovery rate: a practical and powerful approach to multiple testing. Journal of the Royal Statistical Society B 57:289–300.
- Smirnov N (1948) Table for estimating the goodness of fit of empirical distributions. Annals of Mathematical Statistics 19:279–281. (two-sample Kolmogorov–Smirnov test)
- Mardia KV, Jupp PE (2000) Directional Statistics. Wiley. (Rayleigh test)
- Barnes R, Lehman C, Mulla D (2014) Priority-flood: an optimal depression-filling and watershed-labeling algorithm for digital elevation models. Computers & Geosciences 62:117–127.
- O'Callaghan JF, Mark DM (1984) The extraction of drainage networks from digital elevation data. Computer Vision, Graphics, and Image Processing 28:323–344.
- Beven KJ, Kirkby MJ (1979) A physically based, variable contributing area model of basin hydrology. Hydrological Sciences Bulletin 24:43–69.

## 자료원 · Data sources

- Terrain Tiles (Mapzen / Tilezen), Registry of Open Data on AWS, https://registry.opendata.aws/terrain-tiles/ — sources and attribution: https://github.com/tilezen/joerd/blob/master/docs/attribution.md.
- Farr TG, Rosen PA, Caro E, et al. (2007) The Shuttle Radar Topography Mission. Reviews of Geophysics 45:RG2004.
- OpenStreetMap contributors. Map data © OpenStreetMap, Open Database License (ODbL), https://www.openstreetmap.org/copyright.
- Natural Earth. Free vector and raster map data, naturalearthdata.com (public domain): land mask and locator maps.
- Brown JL, Hill DJ, Dolan AM, Carnaval AC, Haywood AM (2018) PaleoClim, high spatial resolution paleoclimate surfaces for global land areas. Scientific Data 5:180254.
- Fick SE, Hijmans RJ (2017) WorldClim 2: new 1-km spatial resolution climate surfaces for global land areas. International Journal of Climatology 37:4302–4315.
- Karger DN, Conrad O, Böhner J, et al. (2017) Climatologies at high resolution for the earth's land surface areas. Scientific Data 4:170122.
- Karger DN, Nobis MP, Normand S, Graham CH, Zimmermann NE (2023) CHELSA-TraCE21k – high-resolution (1 km) downscaled transient temperature and precipitation data since the Last Glacial Maximum. Climate of the Past 19:439–456.
