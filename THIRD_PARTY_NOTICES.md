# Third-party notices

dietmix is an independent implementation. It contains no MixSIAR, JAGS or R code.

- **Model structure.** The mixing model follows the structure documented for MixSIAR (Stock et al. 2018; Stock & Semmens 2016; GPL-3, https://github.com/brianstock/MixSIAR). Only the published model description is used. The model, the NUTS sampler and the diagnostics are a new NumPy / JavaScript implementation.
- **Radiocarbon calibration curves.** IntCal20 (Reimer et al. 2020, *Radiocarbon* 62:725–757) and Marine20 (Heaton et al. 2020, *Radiocarbon* 62:779–820) are bundled as published data files (`scripts/dietmix/data/*.14c`, taken from the IOSACal 0.7.0 distribution) with their citation headers, and are inlined in `index.html`. Please cite them when you calibrate dates.
- **Basemap.** `scripts/dietmix/data/basemap_neasia.json` is derived from Natural Earth 1:50m admin-0 countries (public domain) via the world-atlas 2.0.2 package (ISC licence), clipped to 85–150°E, 24–60°N.
- **SheetJS.** The browser app loads SheetJS Community Edition 0.18.5 (Apache-2.0) from cdnjs to read and write Excel files. It is not bundled.
- **Fonts.** IBM Plex Sans KR and IBM Plex Mono (SIL OFL 1.1) are loaded from Google Fonts.
- **Validation only.** `validation/` runs the R package MixSIAR 3.1.12 (GPL-3) and JAGS 4.3 on MixSIAR's own example data (`killerwhale`, `palmyra`, `lake`, `geese`; shipped with MixSIAR under GPL-3). Those example files are read from the installed MixSIAR package at run time and are not copied into this repository. The result tables in `validation/results/` are summary statistics produced by this comparison.

## Workbench (`workbench/`)

- **Pyodide** 0.27.7 (MPL-2.0), with NumPy (BSD-3), SciPy (BSD-3), pandas (BSD-3) and Matplotlib (PSF-based Matplotlib licence), is loaded from cdn.jsdelivr.net at run time. It is not bundled.
- **Leaflet** 1.9.4 (BSD-2-Clause) is loaded from cdnjs.
- **JSZip** 3.10.1 (MIT or GPL-3.0, used under MIT) is loaded from cdnjs when a Word report or ZIP is made.
- **NanumGothic** (`workbench/fonts/NanumGothic-Regular.ttf`, © NAVER Corporation) is bundled under the SIL Open Font License 1.1; see `workbench/fonts/OFL.txt`.
- **Map tiles.** © OpenStreetMap contributors (ODbL); OpenTopoMap (CC-BY-SA); VWorld (국토교통부) only when the user enters their own API key; Esri World Imagery (© Esri, Maxar, Earthstar Geographics) as a satellite view. Place search uses the OpenStreetMap Nominatim service (data © OpenStreetMap contributors, ODbL) on request only. Tiles are requested by the user's browser and are not redistributed.
- **Example data.** `workbench/examples/stats_example.xlsx` and `workbench/registry/data/neasia_human_collagen_c_n.csv` are values from the publications cited in each row. `isoscape_example.xlsx` and `synthetic_d18o_korea.csv` are synthetic (CC0).
- **GIS tab.**
  - **Libraries loaded on demand.** geotiff.js 2.1.3 (MIT) from jsDelivr reads GeoTIFFs. jsPDF 2.5.1 (MIT) from cdnjs makes layout PDFs. scikit-learn (BSD-3) and pyproj (MIT, with PROJ data) come from the Pyodide distribution. shpjs 4.0.4 (MIT) from jsDelivr reads zipped shapefiles in the SDM workbench.
  - **Elevation.** "Get the DEM for this view" uses the Terrain Tiles on AWS Open Data (Mapzen/Tilezen). Their sources include SRTM (NASA, public domain), GMTED2010 (USGS), ETOPO1 (NOAA) and others; see https://github.com/tilezen/joerd/blob/master/docs/attribution.md.
  - **Place search.** OpenStreetMap Nominatim (data © OpenStreetMap contributors, ODbL); a request is sent only when the user searches.
  - **Other data sources.** NGII, NASA Earthdata, Google Earth Engine and PaleoClim are only linked; their data are downloaded by the user under their own terms.
  - **SDM workbench.** Climate files are read only when the user uploads them or enters a URL. Cite them as: PaleoClim — Brown et al. 2018, Sci. Data 5:180254 (and Fordham et al. 2017 for the Holocene and LGM layers); WorldClim 2.1 — Fick & Hijmans 2017, Int. J. Climatol. 37:4302; CHELSA — Karger et al. 2017, Sci. Data 4:170122, and CHELSA-TraCE21k — Karger et al. 2023, Clim. Past 19:439. "Get OSM water" sends the grid extent to the Overpass API (overpass-api.de, falling back to overpass.kumi.systems); the data are © OpenStreetMap contributors under the ODbL.
  - **Methods.** The methods are implemented from the published descriptions:
    - Horn 1981; Weiss 2001; Riley et al. 1999; Tobler 1993
    - Clark & Evans 1954; Ripley 1976; Getis & Ord 1992
    - Fithian & Hastie 2013; Phillips et al. 2017
    - Barnes et al. 2014 (priority-flood); O'Callaghan & Mark 1984 (D8); Beven & Kirkby 1979 (TWI)
    - Shennan et al. 2013; Timpson et al. 2014; Crema & Bevan 2021
    - No code from QGIS plugins, elapid, maxnet, rcarbon, Maxent or MixSIAR is included.
  - **Citation requests honoured.** MixSIAR (https://github.com/brianstock/MixSIAR#citing-mixsiar) and Maxent (Phillips 2017, tutorial and home page) ask users to cite specific papers; the workbench repeats those requests with every relevant result. The complete reference list is `workbench/docs/references.md`.
- **Example data.** `workbench/examples/gis_example.xlsx` is synthetic (CC0).

