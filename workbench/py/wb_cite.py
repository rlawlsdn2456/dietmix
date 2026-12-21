"""References and citation notices for every analysis of the workbench.

Each result carries `citations = {"software": ..., "notices": [...], "refs": [...]}` so that the page, the
HTML / Word reports and the ZIP bundle all name the methods, models, programs and data that a result rests on.
The lists are chosen from what was actually run (the tables of a statistics run, the interpolation method of an
isoscape, the GIS operation and its settings).

Two models come with explicit citation requests from their authors, repeated here in full:
  * MixSIAR (diet tab) — https://github.com/brianstock/MixSIAR#citing-mixsiar
  * Maxent — Phillips 2017, "A Brief Tutorial on Maxent", and the Maxent home page
The workbench contains no code of either program: both model structures are re-implemented from the papers.
"""

from __future__ import annotations

VERSION = "0.11.0"
URL = "https://rlawlsdn2456.github.io/dietmix/workbench/"

REFS = {
    # ------------------------------------------------------------------ software
    "workbench": f"Kim J (2026) Archaeo-Science Workbench (고고 자연과학 워크벤치), version {VERSION}. {URL} (source: https://github.com/rlawlsdn2456/dietmix). MIT License.",
    "pyodide": "The Pyodide development team (2021–) Pyodide: Python in the browser with WebAssembly. https://pyodide.org. doi:10.5281/zenodo.5156931.",
    "numpy": "Harris CR, Millman KJ, van der Walt SJ, et al. (2020) Array programming with NumPy. Nature 585:357–362.",
    "scipy": "Virtanen P, Gommers R, Oliphant TE, et al. (2020) SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature Methods 17:261–272.",
    "pandas": "McKinney W (2010) Data structures for statistical computing in Python. Proc. 9th Python in Science Conference, 56–61.",
    "matplotlib": "Hunter JD (2007) Matplotlib: a 2D graphics environment. Computing in Science & Engineering 9(3):90–95.",
    "sklearn": "Pedregosa F, Varoquaux G, Gramfort A, et al. (2011) Scikit-learn: machine learning in Python. Journal of Machine Learning Research 12:2825–2830.",
    "proj": "PROJ contributors (2024) PROJ coordinate transformation software library. Open Source Geospatial Foundation. doi:10.5281/zenodo.5884394 (through pyproj).",
    "leaflet": "Agafonkin V and contributors. Leaflet: a JavaScript library for interactive maps. https://leafletjs.com (BSD-2-Clause).",
    # ------------------------------------------------------------------ statistics
    "shapiro": "Shapiro SS, Wilk MB (1965) An analysis of variance test for normality (complete samples). Biometrika 52:591–611.",
    "levene": "Brown MB, Forsythe AB (1974) Robust tests for the equality of variances. Journal of the American Statistical Association 69:364–367.",
    "welch": "Welch BL (1951) On the comparison of several mean values: an alternative approach. Biometrika 38:330–336.",
    "kruskal": "Kruskal WH, Wallis WA (1952) Use of ranks in one-criterion variance analysis. Journal of the American Statistical Association 47:583–621.",
    "mannwhitney": "Mann HB, Whitney DR (1947) On a test of whether one of two random variables is stochastically larger than the other. Annals of Mathematical Statistics 18:50–60.",
    "gameshowell": "Games PA, Howell JF (1976) Pairwise multiple comparison procedures with unequal n's and/or variances: a Monte Carlo study. Journal of Educational Statistics 1:113–125.",
    "dunn": "Dunn OJ (1964) Multiple comparisons using rank sums. Technometrics 6:241–252.",
    "holm": "Holm S (1979) A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics 6:65–70.",
    "cohen": "Hedges LV (1981) Distribution theory for Glass's estimator of effect size and related estimators. Journal of Educational Statistics 6:107–128. (Hedges' g)",
    "cramer": "Cramér H (1946) Mathematical Methods of Statistics. Princeton University Press. (Cramér's V)",
    "pca": "Jolliffe IT (2002) Principal Component Analysis, 2nd ed. Springer.",
    "siber": "Jackson AL, Inger R, Parnell AC, Bearhop S (2011) Comparing isotopic niche widths among and within communities: SIBER – Stable Isotope Bayesian Ellipses in R. Journal of Animal Ecology 80:595–602.",
    "layman": "Layman CA, Arrington DA, Montaña CG, Post DM (2007) Can stable isotope ratios provide for community-wide measures of trophic structure? Ecology 88:42–48.",
    "deniro": "DeNiro MJ (1985) Postmortem preservation and alteration of in vivo bone collagen isotope ratios in relation to palaeodietary reconstruction. Nature 317:806–809.",
    "ambrose": "Ambrose SH (1990) Preparation and characterization of bone and tooth collagen for isotopic analysis. Journal of Archaeological Science 17:431–451.",
    "vanklinken": "van Klinken GJ (1999) Bone collagen quality indicators for palaeodietary and radiocarbon measurements. Journal of Archaeological Science 26:687–695.",
    "leethorp": "Lee-Thorp JA, Sealy JC, van der Merwe NJ (1989) Stable carbon isotope ratio differences between bone collagen and bone apatite, and their relationship to diet. Journal of Archaeological Science 16:585–599.",
    "craig": "Craig H (1961) Isotopic variations in meteoric waters. Science 133:1702–1703.",
    "dansgaard": "Dansgaard W (1964) Stable isotopes in precipitation. Tellus 16:436–468.",
    "oleary": "O'Leary MH (1988) Carbon isotopes in photosynthesis. BioScience 38:328–336.",
    "tukey": "Tukey JW (1977) Exploratory Data Analysis. Addison-Wesley. (1.5 × IQR rule)",
    # ------------------------------------------------------------------ isoscapes
    "matheron": "Matheron G (1963) Principles of geostatistics. Economic Geology 58:1246–1266.",
    "cressie": "Cressie NAC (1993) Statistics for Spatial Data, revised ed. Wiley.",
    "shepard": "Shepard D (1968) A two-dimensional interpolation function for irregularly-spaced data. Proc. 23rd ACM National Conference, 517–524.",
    "moran": "Moran PAP (1950) Notes on continuous stochastic phenomena. Biometrika 37:17–23.",
    "bowen": "Bowen GJ (2010) Isoscapes: spatial pattern in isotopic biogeochemistry. Annual Review of Earth and Planetary Sciences 38:161–187.",
    "west": "West JB, Bowen GJ, Dawson TE, Tu KP (eds) (2010) Isoscapes: Understanding Movement, Pattern, and Process on Earth through Isotope Mapping. Springer.",
    "bataille": "Bataille CP, Crowley BE, Wooller MJ, Bowen GJ (2020) Advances in global bioavailable strontium isoscapes. Palaeogeography, Palaeoclimatology, Palaeoecology 555:109849.",
    "brand2014": "Brand WA, Coplen TB, Vogl J, Rosner M, Prohaska T (2014) Assessment of international reference materials for isotope-ratio analysis (IUPAC Technical Report). Pure and Applied Chemistry 86:425–467. doi:10.1515/pac-2013-1023",
    "chenery": "Chenery CA, Pashley V, Lamb AL, Sloane HJ, Evans JA (2012) The oxygen isotope relationship between the phosphate and structural carbonate fractions of human bioapatite. Rapid Communications in Mass Spectrometry 26:309–319.",
    "daux": "Daux V, Lécuyer C, Héran M-A, et al. (2008) Oxygen isotope fractionation between human phosphate and water revisited. Journal of Human Evolution 55:1138–1147.",
    "naturalearth": "Natural Earth. Free vector and raster map data, naturalearthdata.com (public domain): land mask and locator maps.",
    # ------------------------------------------------------------------ GIS
    "terraintiles": "Terrain Tiles (Mapzen / Tilezen), Registry of Open Data on AWS, https://registry.opendata.aws/terrain-tiles/ — sources and attribution: https://github.com/tilezen/joerd/blob/master/docs/attribution.md.",
    "srtm": "Farr TG, Rosen PA, Caro E, et al. (2007) The Shuttle Radar Topography Mission. Reviews of Geophysics 45:RG2004.",
    "horn": "Horn BKP (1981) Hill shading and the reflectance map. Proceedings of the IEEE 69:14–47.",
    "weiss": "Weiss AD (2001) Topographic position and landforms analysis. Poster, ESRI International User Conference, San Diego.",
    "riley": "Riley SJ, DeGloria SD, Elliot R (1999) A terrain ruggedness index that quantifies topographic heterogeneity. Intermountain Journal of Sciences 5:23–27.",
    "tobler": "Tobler W (1993) Three presentations on geographical analysis and modeling: non-isotropic geographic modeling. NCGIA Technical Report 93-1.",
    "dijkstra": "Dijkstra EW (1959) A note on two problems in connexion with graphs. Numerische Mathematik 1:269–271.",
    "wheatley": "Wheatley D (1995) Cumulative viewshed analysis: a GIS-based method for investigating intervisibility, and its archaeological application. In: Lock G, Stančič Z (eds) Archaeology and Geographical Information Systems. Taylor & Francis, 171–185.",
    "conolly": "Conolly J, Lake M (2006) Geographical Information Systems in Archaeology. Cambridge University Press.",
    "clarkevans": "Clark PJ, Evans FC (1954) Distance to nearest neighbor as a measure of spatial relationships in populations. Ecology 35:445–453.",
    "ripley": "Ripley BD (1976) The second-order analysis of stationary point processes. Journal of Applied Probability 13:255–266.",
    "besag": "Besag J (1977) Contribution to the discussion of Dr Ripley's paper. Journal of the Royal Statistical Society B 39:193–195. (L function)",
    "lefever": "Lefever DW (1926) Measuring geographic concentration by means of the standard deviational ellipse. American Journal of Sociology 32:88–94.",
    "silverman": "Silverman BW (1986) Density Estimation for Statistics and Data Analysis. Chapman & Hall.",
    "scott": "Scott DW (1992) Multivariate Density Estimation: Theory, Practice, and Visualization. Wiley.",
    "getisord": "Getis A, Ord JK (1992) The analysis of spatial association by use of distance statistics. Geographical Analysis 24:189–206.",
    "ordgetis": "Ord JK, Getis A (1995) Local spatial autocorrelation statistics: distributional issues and an application. Geographical Analysis 27:286–306.",
    "ks": "Smirnov N (1948) Table for estimating the goodness of fit of empirical distributions. Annals of Mathematical Statistics 19:279–281. (two-sample Kolmogorov–Smirnov test)",
    "rayleigh": "Mardia KV, Jupp PE (2000) Directional Statistics. Wiley. (Rayleigh test)",
    "osm": "OpenStreetMap contributors. Map data © OpenStreetMap, Open Database License (ODbL), https://www.openstreetmap.org/copyright.",
    # ------------------------------------------------------------------ hydrology on DEMs
    "barnes": "Barnes R, Lehman C, Mulla D (2014) Priority-flood: an optimal depression-filling and watershed-labeling algorithm for digital elevation models. Computers & Geosciences 62:117–127.",
    "ocallaghan": "O'Callaghan JF, Mark DM (1984) The extraction of drainage networks from digital elevation data. Computer Vision, Graphics, and Image Processing 28:323–344.",
    "beven": "Beven KJ, Kirkby MJ (1979) A physically based, variable contributing area model of basin hydrology. Hydrological Sciences Bulletin 24:43–69.",
    # ------------------------------------------------------------------ distribution models
    "maxent2006": "Phillips SJ, Anderson RP, Schapire RE (2006) Maximum entropy modeling of species geographic distributions. Ecological Modelling 190:231–259.",
    "maxent2008": "Phillips SJ, Dudík M (2008) Modeling of species distributions with Maxent: new extensions and a comprehensive evaluation. Ecography 31:161–175.",
    "maxent2017": "Phillips SJ, Anderson RP, Dudík M, Schapire RE, Blair ME (2017) Opening the black box: an open-source release of Maxent. Ecography 40:887–893.",
    "maxent_tutorial": "Phillips SJ (2017) A Brief Tutorial on Maxent. Available from url: http://biodiversityinformatics.amnh.org/open_source/maxent/.",
    "maxent_software": "Phillips SJ, Dudík M, Schapire RE. Maxent software for modeling species niches and distributions (Version 3.4.1). Available from url: http://biodiversityinformatics.amnh.org/open_source/maxent/. [not used by the workbench; cited as the program whose model is re-implemented]",
    "fithian": "Fithian W, Hastie T (2013) Finite-sample equivalence in statistical models for presence-only data. Annals of Applied Statistics 7:1917–1939.",
    "renner": "Renner IW, Warton DI (2013) Equivalence of MAXENT and Poisson point process models for species distribution modeling in ecology. Biometrics 69:274–281.",
    "elith2011": "Elith J, Phillips SJ, Hastie T, Dudík M, Chee YE, Yates CJ (2011) A statistical explanation of MaxEnt for ecologists. Diversity and Distributions 17:43–57.",
    "merow": "Merow C, Smith MJ, Silander JA (2013) A practical guide to MaxEnt for modeling species' distributions: what it does, and why inputs and settings matter. Ecography 36:1058–1069.",
    "fielding": "Fielding AH, Bell JF (1997) A review of methods for the assessment of prediction errors in conservation presence/absence models. Environmental Conservation 24:38–49.",
    "liu": "Liu C, White M, Newell G (2013) Selecting thresholds for the prediction of species occurrence with presence-only data. Journal of Biogeography 40:778–789.",
    "roberts": "Roberts DR, Bahn V, Ciuti S, et al. (2017) Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. Ecography 40:913–929.",
    "elith2010": "Elith J, Kearney M, Phillips S (2010) The art of modelling range-shifting species. Methods in Ecology and Evolution 1:330–342. (novel conditions, MESS)",
    "breiman": "Breiman L (2001) Random forests. Machine Learning 45:5–32.",
    "anselin1995": "Anselin L (1995) Local indicators of spatial association—LISA. Geographical Analysis 27:93–115.",
    "bh1995": "Benjamini Y, Hochberg Y (1995) Controlling the false discovery rate: a practical and powerful approach to multiple testing. Journal of the Royal Statistical Society B 57:289–300.",
    "hengl2007": "Hengl T, Heuvelink GBM, Rossiter DG (2007) About regression-kriging: from equations to case studies. Computers & Geosciences 33:1301–1315.",
    "hengl2018": "Hengl T, Nussbaum M, Wright MN, Heuvelink GBM, Gräler B (2018) Random forest as a generic framework for predictive modeling of spatial and spatio-temporal variables. PeerJ 6:e5518.",
    "valavi2019": "Valavi R, Elith J, Lahoz-Monfort JJ, Guillera-Arroita G (2019) blockCV: an R package for generating spatially or environmentally separated folds for k-fold cross-validation of species distribution models. Methods in Ecology and Evolution 10:225–232.",
    "courtiol2017": "Courtiol A, Rousset F (2017) Modelling isoscapes using mixed models. bioRxiv 207662. doi:10.1101/207662",
    "courtiol2019": "Courtiol A, Rousset F, Rohwäder M-S, Soto DX, Lehnert LS, Voigt CC, Hobson KA, Wassenaar LI, Kramer-Schadt S (2019) Isoscape computation and inference of spatial origins with mixed models using the R package IsoriX. In: Hobson KA, Wassenaar LI (eds) Tracking Animal Migration with Stable Isotopes, 2nd edn. Academic Press, London, pp 207–236. doi:10.1016/B978-0-12-814723-8.00009-X",
    "isorix_pkg": "Courtiol A, Rousset F, Kramer-Schadt S. IsoriX: isoscape computation and inference of spatial origins using mixed models (R package). https://CRAN.R-project.org/package=IsoriX ; https://courtiol.r-universe.dev/IsoriX",
    "rousset2014": "Rousset F, Ferdy J-B (2014) Testing environmental and genetic effects in the presence of spatial autocorrelation. Ecography 37:781–790.",
    "fisher1925": "Fisher RA (1925) Statistical Methods for Research Workers. Oliver and Boyd, Edinburgh.",
    "pollard2011": "Pollard AM, Pellegrini M, Lee-Thorp JA (2011) Technical note: some observations on the conversion of dental enamel δ18Op values to δ18Ow to determine human mobility. American Journal of Physical Anthropology 145:499–504.",
    "wunder2010": "Wunder MB (2010) Using isoscapes to model probability surfaces for determining geographic origins. In: West JB, Bowen GJ, Dawson TE, Tu KP (eds) Isoscapes. Springer, Dordrecht, pp 251–270.",
    "ma2020": "Ma C, Vander Zanden HB, Wunder MB, Bowen GJ (2020) assignR: an R package for isotope-based geographic assignment. Methods in Ecology and Evolution 11:996–1001.",
    "ramirez2010": "Ramirez-Villegas J, Jarvis A (2010) Downscaling global circulation model outputs: the delta method. Decision and Policy Analysis Working Paper 1. CIAT, Cali.",
    "balasse2012": "Balasse M, Obein G, Ughetto-Monfrin J, Mainland I (2012) Investigating seasonality and season of birth in past herds: a reference set of sheep enamel stable oxygen isotope ratios. Archaeometry 54:349–368.",
    "passey2002": "Passey BH, Cerling TE (2002) Tooth enamel mineralization in ungulates: implications for recovering a primary isotopic time-series. Geochimica et Cosmochimica Acta 66:3225–3234.",
    "hirzel2006": "Hirzel AH, Le Lay G, Helfer V, Randin C, Guisan A (2006) Evaluating the ability of habitat suitability models to predict species presences. Ecological Modelling 199:142–152.",
    "muscarella2014": "Muscarella R, Galante PJ, Soley-Guardia M, et al. (2014) ENMeval: an R package for conducting spatially independent evaluations and estimating optimal model complexity for Maxent ecological niche models. Methods in Ecology and Evolution 5:1198–1205.",
    "kass2021": "Kass JM, Muscarella R, Galante PJ, et al. (2021) ENMeval 2.0: redesigned for customizable and reproducible modeling of species' niches and distributions. Methods in Ecology and Evolution 12:1602–1608.",
    "webr": "webR: R compiled to WebAssembly for the browser. https://docs.r-wasm.org/webr/",
    "mccullagh": "McCullagh P, Nelder JA (1989) Generalized Linear Models, 2nd ed. Chapman & Hall.",
    "dormann": "Dormann CF, Elith J, Bacher S, et al. (2013) Collinearity: a review of methods to deal with it and a simulation study evaluating their performance. Ecography 36:27–46.",
    "paleoclim": "Brown JL, Hill DJ, Dolan AM, Carnaval AC, Haywood AM (2018) PaleoClim, high spatial resolution paleoclimate surfaces for global land areas. Scientific Data 5:180254.",
    "worldclim": "Fick SE, Hijmans RJ (2017) WorldClim 2: new 1-km spatial resolution climate surfaces for global land areas. International Journal of Climatology 37:4302–4315.",
    "chelsa": "Karger DN, Conrad O, Böhner J, et al. (2017) Climatologies at high resolution for the earth's land surface areas. Scientific Data 4:170122.",
    "chelsatrace": "Karger DN, Nobis MP, Normand S, Graham CH, Zimmermann NE (2023) CHELSA-TraCE21k – high-resolution (1 km) downscaled transient temperature and precipitation data since the Last Glacial Maximum. Climate of the Past 19:439–456.",
    # ------------------------------------------------------------------ radiocarbon
    "intcal20": "Reimer PJ, Austin WEN, Bard E, et al. (2020) The IntCal20 Northern Hemisphere radiocarbon age calibration curve (0–55 cal kBP). Radiocarbon 62:725–757.",
    "marine20": "Heaton TJ, Köhler P, Butzin M, et al. (2020) Marine20 — the marine radiocarbon age calibration curve (0–55,000 cal BP). Radiocarbon 62:779–820.",
    "bronkramsey": "Bronk Ramsey C (2009) Bayesian analysis of radiocarbon dates. Radiocarbon 51:337–360.",
    "shennan": "Shennan S, Downey SS, Timpson A, et al. (2013) Regional population collapse followed initial agriculture booms in mid-Holocene Europe. Nature Communications 4:2486.",
    "timpson": "Timpson A, Colledge S, Crema E, et al. (2014) Reconstructing regional population fluctuations in the European Neolithic using radiocarbon dates: a new case-study using an improved method. Journal of Archaeological Science 52:549–557.",
    "crema2016": "Crema ER, Habu J, Kobayashi K, Madella M (2016) Summed probability distribution of 14C dates suggests regional divergences in the population dynamics of the Jomon period in eastern Japan. PLoS ONE 11:e0154809.",
    "crema2021": "Crema ER, Bevan A (2021) Inference from large sets of radiocarbon dates: software and methods. Radiocarbon 63:23–39. (rcarbon)",
    # ------------------------------------------------------------------ MixSIAR (diet tab)
    "mixsiar_manual": "Stock BC, Semmens BX (2016) MixSIAR GUI User Manual. Version 3.1. https://github.com/brianstock/MixSIAR. doi:10.5281/zenodo.1209993.",
    "mixsiar2018": "Stock BC, Jackson AL, Ward EJ, Parnell AC, Phillips DL, Semmens BX (2018) Analyzing mixing systems using a new generation of Bayesian tracer mixing models. PeerJ 6:e5096. https://doi.org/10.7717/peerj.5096",
    "mixsir": "Moore JW, Semmens BX (2008) Incorporating uncertainty and prior information into stable isotope mixing models. Ecology Letters 11:470–480.",
    "siar": "Parnell AC, Inger R, Bearhop S, Jackson AL (2010) Source partitioning using stable isotopes: coping with too much variation. PLoS ONE 5:e9672.",
    "semmens2009": "Semmens BX, Ward EJ, Moore JW, Darimont CT (2009) Quantifying inter- and intra-population niche variability using hierarchical Bayesian stable isotope mixing models. PLoS ONE 4:e6187.",
    "francis2011": "Francis TB, Schindler DE, Holtgrieve GW, Larson ER, Scheuerell MD, Semmens BX, Ward EJ (2011) Habitat structure determines resource use by zooplankton in temperate lakes. Ecology Letters 14:364–372.",
    "ward2010": "Ward EJ, Semmens BX, Schindler DE (2010) Including source uncertainty and prior information in the analysis of stable isotope mixing models. Environmental Science & Technology 44:4645–4650.",
    "parnell2013": "Parnell AC, Phillips DL, Bearhop S, Semmens BX, Ward EJ, Moore JW, Jackson AL, Grey J, Kelley DJ, Inger R (2013) Bayesian stable isotope mixing models. Environmetrics 24:387–399.",
    "stock2016": "Stock BC, Semmens BX (2016) Unifying error structures in commonly used biotracer mixing models. Ecology 97:2562–2569.",
}

# What each MixSIAR paper is cited for (the wording of the MixSIAR "Citing MixSIAR" list)
MIXSIAR = [
    ("mixsiar_manual", "MixSIAR 결과를 쓸 때 항상 (매뉴얼)", "always, when MixSIAR-type results are published (the manual)"),
    ("mixsiar2018", "MixSIAR 모형 틀", "the MixSIAR model framework"),
    ("mixsir", "베이지안 혼합모형의 1차 인용 (MixSIR)", "the primary citation for Bayesian mixing models (MixSIR)"),
    ("siar", "잔차 오차항을 쓸 때 (SIAR)", "when the residual error term is used (SIAR)"),
    ("semmens2009", "위계 구조·무작위효과를 쓸 때", "when a hierarchical structure / random effects are used"),
    ("francis2011", "연속 효과를 쓸 때", "when continuous effects are used"),
    ("ward2010", "식이원 적합(식이원 불확실성)을 쓸 때", "when source fitting is used"),
    ("parnell2013", "모형의 수학적 기술", "the math underlying the models"),
    ("stock2016", "오차 구조(과정 / 잔차 / 과정×잔차)의 설명", "the error structures (process only / resid only / process × resid)"),
]

NOTICE = {
    "maxent": (
        "MaxEnt 인용 안내: 이 결과는 Maxent 프로그램(maxent.jar)을 실행한 것이 아니라, Maxent의 모형을 출현-배경 가중 로지스틱 회귀(비균질 포아송 점과정과 동등; Fithian & Hastie 2013; Renner & Warton 2013; Phillips et al. 2017의 maxnet 정식화)로 "
        "독립 구현한 것입니다. 발표할 때는 Maxent 원 논문(Phillips, Anderson & Schapire 2006; Phillips & Dudík 2008; Phillips et al. 2017)을 인용하고, 방법에는 'Maxent 버전'이 아니라 이 워크벤치의 버전과 설정(특성 종류, 정칙화 배수 β, 배경 지점 수와 영역, 출력 cloglog, 교차검증 방식, 기준값 규칙)을 적으십시오. "
        "Maxent 프로그램의 결과와 수치가 완전히 같지는 않습니다(특성 선택 기본값, 정칙화 계수표, 변수 기여도 계산이 다름).",
        "Citing MaxEnt: this result does not come from the Maxent program (maxent.jar). The Maxent model was re-implemented as an infinitely weighted presence–background logistic regression (equivalent to an inhomogeneous Poisson point process; Fithian & Hastie 2013; "
        "Renner & Warton 2013; the maxnet formulation of Phillips et al. 2017). When publishing, cite the Maxent papers (Phillips, Anderson & Schapire 2006; Phillips & Dudík 2008; Phillips et al. 2017) and report this workbench's version and settings "
        "(feature classes, regularisation multiplier β, number and area of background points, cloglog output, cross-validation, threshold rule) rather than a Maxent version. Numbers are not identical to the Maxent program (feature defaults, regularisation table and variable contributions differ)."),
    "mixsiar": (
        "MixSIAR 인용 안내: 식단(MixSIAR) 탭의 dietmix는 MixSIAR의 모형 구조를 독립적으로 다시 구현한 것으로 MixSIAR 코드를 포함하지 않습니다. MixSIAR 저자들의 요청에 따라 결과를 발표할 때 MixSIAR 매뉴얼(Stock & Semmens 2016, doi:10.5281/zenodo.1209993)과 "
        "Stock et al. (2018), 그리고 사용한 옵션에 해당하는 문헌(잔차 오차: Parnell et al. 2010; 무작위효과: Semmens et al. 2009; 연속 효과: Francis et al. 2011; 식이원 적합: Ward et al. 2010; 수학: Parnell et al. 2013; 오차 구조: Stock & Semmens 2016; 1차 인용: Moore & Semmens 2008)을 반드시 인용하십시오.",
        "Citing MixSIAR: dietmix (the diet tab) re-implements the MixSIAR model structure and contains no MixSIAR code. As the MixSIAR authors request, cite the MixSIAR manual (Stock & Semmens 2016, doi:10.5281/zenodo.1209993) and Stock et al. (2018), "
        "plus the papers for the options used (residual error: Parnell et al. 2010; random effects: Semmens et al. 2009; continuous effects: Francis et al. 2011; source fitting: Ward et al. 2010; the math: Parnell et al. 2013; error structures: Stock & Semmens 2016; primary citation: Moore & Semmens 2008)."),
    "calib": (
        "보정곡선 인용: 방사성탄소 보정 결과에는 IntCal20(Reimer et al. 2020)과, 해양 곡선을 썼다면 Marine20(Heaton et al. 2020)을 반드시 인용하십시오. 곡선 자료는 IntCal 작업단이 공개한 파일을 그대로 씁니다.",
        "Calibration curves: results that use radiocarbon calibration must cite IntCal20 (Reimer et al. 2020) and, when the marine curve is used, Marine20 (Heaton et al. 2020). The curve files are those released by the IntCal Working Group."),
    "data": (
        "자료원 표기: 지도 타일·DEM·수계·기후 자료를 그림에 쓰면 해당 자료원(예: © OpenStreetMap contributors, Terrain Tiles/SRTM, PaleoClim·WorldClim·CHELSA)을 도판 설명에 적으십시오.",
        "Data credits: figures that show map tiles, DEMs, water features or climate layers must credit their sources (e.g. © OpenStreetMap contributors, Terrain Tiles / SRTM, PaleoClim, WorldClim, CHELSA) in the caption."),
    "draft": (
        "방법·결과 문장은 자동으로 쓴 초안입니다. 수치와 해석을 연구자가 확인한 뒤 쓰십시오.",
        "The methods and results sentences are generated drafts; check the numbers and interpretation before use."),
}

CORE = ["workbench", "pyodide", "numpy", "scipy", "pandas", "matplotlib"]


def _t(lang, pair):
    return pair[1] if lang == "en" else pair[0]


def build(keys, notices, lang):
    seen, refs = set(), []
    for k in list(keys) + CORE:
        if k in REFS and k not in seen:
            seen.add(k)
            refs.append(REFS[k])
    return {"software": REFS["workbench"], "notices": [_t(lang, NOTICE[n]) for n in notices] + [_t(lang, NOTICE["draft"])], "refs": refs, "keys": [k for k in list(keys) + CORE if k in seen]}


def for_stats(out, lang, opts=None):
    t = set((out.get("tables") or {}).keys())
    keys = []
    if "tests" in t:
        keys += ["shapiro", "levene", "welch", "kruskal", "mannwhitney", "cohen"]
    if "posthoc_gh" in t:
        keys += ["gameshowell"]
    if "posthoc_dunn" in t:
        keys += ["dunn", "holm"]
    if t & {"chi_tab", "chi_res"}:
        keys += ["cramer"]
    if t & {"pca_eigen", "pca_load"}:
        keys += ["pca"]
    if "niche" in t:
        keys += ["siber", "layman"]
    if "qc" in t:
        keys += ["deniro", "ambrose", "vanklinken"]
    if (opts or {}).get("offset"):
        keys += ["leethorp"]
    if "lmwl" in t:
        keys += ["craig", "dansgaard"]
    if "c3c4" in t:
        keys += ["oleary"]
    if "outliers" in t:
        keys += ["tukey"]
    return build(keys, [], lang)


def for_isoscape(opts, out, lang):
    m = str((opts or {}).get("method", "")).lower()
    keys = ["bowen", "west"]
    keys += ["shepard"] if "idw" in m else ["matheron", "cressie"]
    keys += ["moran"]
    conv = str((opts or {}).get("convert", "") or "")
    if conv in ("carb_vsmow", "carb_dw"):
        keys += ["brand2014"]
    if conv == "carb_dw":
        keys += ["chenery"]
    if conv == "phos_dw":
        keys += ["daux"]
    if str((opts or {}).get("isotope", "")).lower() == "sr":
        keys += ["bataille"]
    keys += ["naturalearth", "leaflet", "osm"]
    return build(keys, ["data"], lang)


GIS_KEYS = {
    "terrain": ["horn", "weiss", "riley", "terraintiles", "srtm", "conolly"],
    "catchment": ["tobler", "dijkstra", "conolly", "terraintiles", "srtm"],
    "watershed": ["barnes", "ocallaghan", "terraintiles", "srtm"],
    "viewshed": ["wheatley", "conolly", "terraintiles", "srtm"],
    "pattern": ["clarkevans", "ripley", "besag", "lefever"],
    "kde": ["silverman", "scott"],
    "hotspot": ["getisord", "ordgetis", "holm"],
    "siteloc": ["ks", "mannwhitney", "rayleigh", "horn"],
    "spd": ["intcal20", "marine20", "bronkramsey", "shennan", "timpson", "crema2016", "crema2021"],
}


def for_gis(op, payload, out, lang):
    if op == "sdm":
        model = payload.get("model", "maxent")
        keys = []
        if model == "maxent":
            keys += ["maxent2006", "maxent2008", "maxent2017", "fithian", "renner", "elith2011", "merow", "maxent_tutorial", "maxent_software"]
        elif model == "glm":
            keys += ["mccullagh"]
        else:
            keys += ["breiman"]
        keys += ["fielding", "sklearn"]
        if payload.get("cv") == "block":
            keys += ["roberts"]
        if payload.get("threshold") == "maxsss":
            keys += ["liu"]
        if payload.get("project_groups"):
            keys += ["elith2010"]
        keys += ["dormann", "hirzel2006"]
        if payload.get("tune"):
            keys += ["muscarella2014", "kass2021"]
        import wb_gis as G
        src = " ".join(str(G.RASTERS[k].get("source", "")) + " " + str(G.RASTERS[k].get("name", "")) for k in payload.get("keys", []) if k in G.RASTERS).lower()
        if "d8" in src or "twi" in src:
            keys += ["barnes", "ocallaghan"]
        if "twi" in src or "습윤" in src or "wetness" in src:
            keys += ["beven"]
        if "크리깅" in src or "보간" in src or "interpolated" in src:
            keys += ["matheron", "shepard"]
        if "openstreetmap" in src or "osm" in src:
            keys += ["osm"]
        if "bio" in src:
            keys += ["paleoclim", "worldclim", "chelsa"]
        keys += ["horn", "terraintiles", "srtm"]
        return build(keys, (["maxent"] if model == "maxent" else []) + ["data"], lang)
    if op in GIS_KEYS:
        return build(GIS_KEYS[op], ["calib"] if op == "spd" else ["data"] if op in ("terrain", "catchment", "watershed", "viewshed") else [], lang)
    return None


RECIPE = {"lisa": ["moran", "anselin1995", "getisord", "ordgetis", "bh1995"], "isoscape_cov": ["matheron", "cressie", "shepard", "hengl2007", "hengl2018", "breiman", "roberts", "valavi2019", "bowen"],
          "assign": ["wunder2010", "ma2020", "bowen"], "delta": ["ramirez2010", "paleoclim", "worldclim"], "sealevel": ["terraintiles", "srtm"],
          "cosfit": ["balasse2012", "passey2002"], "combine": ["tobler", "wunder2010"], "calc": []}


def attach(name, args, out):
    """Add `citations` to a result dictionary (called by wb_api for every analysis)."""
    if not isinstance(out, dict) or not (out.get("tables") or out.get("figures")):
        return out
    lang = (args.get("opts") or {}).get("lang") or args.get("lang") or "ko"
    c = None
    if name == "stats":
        c = for_stats(out, lang, args.get("opts") or {})
    elif name == "isoscape":
        c = for_isoscape(args.get("opts") or {}, out, lang)
    elif name == "gis":
        c = for_gis(args.get("op", ""), args, out, lang)
    elif name == "isorix":
        op = args.get("op", "")
        keys = ["courtiol2019", "courtiol2017", "isorix_pkg", "rousset2014", "bowen"]
        if op == "calib":
            keys += {"desk": ["daux", "chenery", "brand2014", "pollard2011"]}.get(args.get("method"), [])
        if op == "find":
            keys += ["fisher1925"]
        c = build(keys, [], lang)
    elif name == "recipe":
        c = build(RECIPE.get(args.get("op", ""), []), [], lang) if args.get("op") in RECIPE else None
    if c:
        out["citations"] = c
    return out


def catalogue(lang="ko"):
    """Everything, grouped, for the manual tab of the page."""
    groups = [
        (("프로그램과 계산 라이브러리", "Software and libraries"), ["workbench", "pyodide", "numpy", "scipy", "pandas", "matplotlib", "sklearn", "proj", "leaflet"]),
        (("MixSIAR (식단 탭) — 반드시 인용", "MixSIAR (diet tab) — must be cited"), [k for k, _, _ in MIXSIAR]),
        (("MaxEnt·분포 모형 — 반드시 인용", "MaxEnt and distribution models — must be cited"), ["maxent2006", "maxent2008", "maxent2017", "maxent_tutorial", "maxent_software", "fithian", "renner", "elith2011", "merow", "fielding", "liu", "roberts", "elith2010", "dormann", "mccullagh", "breiman", "hirzel2006", "muscarella2014", "kass2021", "valavi2019"]),
        (("방사성탄소 보정·SPD", "Radiocarbon calibration and SPD"), ["intcal20", "marine20", "bronkramsey", "shennan", "timpson", "crema2016", "crema2021"]),
        (("통계·동위원소", "Statistics and isotopes"), ["shapiro", "levene", "welch", "kruskal", "mannwhitney", "gameshowell", "dunn", "holm", "cohen", "cramer", "pca", "siber", "layman", "tukey", "deniro", "ambrose", "vanklinken", "leethorp", "craig", "dansgaard", "oleary"]),
        (("아이소스케이프", "Isoscapes"), ["bowen", "west", "matheron", "cressie", "shepard", "moran", "bataille", "brand2014", "chenery", "daux", "hengl2007", "hengl2018", "wunder2010", "ma2020", "courtiol2017", "courtiol2019", "isorix_pkg", "rousset2014", "fisher1925", "pollard2011", "balasse2012", "passey2002", "ramirez2010"]),
        (("지형·공간통계", "Terrain and spatial statistics"), ["horn", "weiss", "riley", "tobler", "dijkstra", "wheatley", "conolly", "clarkevans", "ripley", "besag", "lefever", "silverman", "scott", "getisord", "ordgetis", "anselin1995", "bh1995", "ks", "rayleigh", "barnes", "ocallaghan", "beven"]),
        (("자료원", "Data sources"), ["terraintiles", "srtm", "osm", "naturalearth", "paleoclim", "worldclim", "chelsa", "chelsatrace"]),
    ]
    why = {k: _t(lang, (ko, en)) for k, ko, en in MIXSIAR}
    return {"notices": [_t(lang, NOTICE[n]) for n in ("mixsiar", "maxent", "calib", "data")],
            "groups": [{"title": _t(lang, g), "refs": [REFS[k] + (f" — {why[k]}" if k in why else "") for k in keys]} for g, keys in groups]}
