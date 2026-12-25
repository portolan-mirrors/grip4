"""Shared constants for the GRIP4 mirror: upstream record, layout, URLs.

Every other script imports from here, so a path or a URL is defined once.
"""
from __future__ import annotations

SLUG = "grip4"
CONTACT = "nissim@radiant.earth"
REPO = "https://github.com/portolan-mirrors/grip4"
HOSTING = "https://source.coop/portolan-mirrors/grip4"
PUBLIC = "https://data.source.coop/portolan-mirrors/grip4"
BROWSER = "https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4"
S3_PUBLIC = "s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4"
# A generic client name, no personal details.
USER_AGENT = "portolan-mirrors-sync/1.0 (+https://github.com/portolan-mirrors/grip4)"

# Zenodo: record 6420961 (concept 6420960) is GRIP4, "Version 4 - 2018".
CONCEPT_RECID = "6420960"
RECORD_ID = "6420961"
DOI = "10.5281/zenodo.6420961"
ZENODO_API = "https://zenodo.org/api/records"
ZENODO_RECORD = "https://zenodo.org/records"
GLOBIO_PAGE = "https://www.globio.info/download-grip-dataset"
PBL_DOWNLOADS = "https://dataportaal.pbl.nl/downloads/GRIP4/"
PAPER_DOI = "https://doi.org/10.1088/1748-9326/aabd42"
CITATION = ("Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, A.M. (2018): "
            "Global patterns of current and future road infrastructure. Environmental "
            "Research Letters, 13-064006.")

# The seven GRIP regions, as the publisher numbers and names them.
REGIONS = {
    1: ("north-america", "North America"),
    2: ("central-south-america", "Central and South America"),
    3: ("africa", "Africa"),
    4: ("europe", "Europe"),
    5: ("middle-east-central-asia", "Middle East and Central Asia"),
    6: ("south-east-asia", "South and East Asia"),
    7: ("oceania", "Oceania"),
}
# The six density grids: upstream zip stem -> (item id, title).
DENSITY = {
    "total": ("total", "Total road density, all types combined"),
    "tp1": ("tp1", "Type 1 road density (highways)"),
    "tp2": ("tp2", "Type 2 road density (primary roads)"),
    "tp3": ("tp3", "Type 3 road density (secondary roads)"),
    "tp4": ("tp4", "Type 4 road density (tertiary roads)"),
    "tp5": ("tp5", "Type 5 road density (local roads)"),
}


def region_zip(n: int) -> str:
    return f"GRIP4_Region{n}_vector_fgdb.zip"


def density_zip(stem: str) -> str:
    return f"GRIP4_density_{stem}.zip"


ATTRIBUTE_XLSX = "GRIP4_AttributeDescription.xlsx"
RECORD_DESCRIPTION = "record_description.html"   # in <work>/raw
GLOBIO_PAGE_FILE = "globio_download_page.html"   # in <work>/raw


def wanted_files() -> list[str]:
    """Every record file the build reads (fgdb per region, density grids, attributes)."""
    return ([region_zip(n) for n in REGIONS] + [density_zip(s) for s in DENSITY]
            + [ATTRIBUTE_XLSX])

LAND_AREA_ID = "land-area"
# The publisher's five density classes (m/km2), from GRIP4_density_m_km2.lyr in
# every density zip ("0 - 10", "10 - 100", "100 - 250", "250 - 1,000",
# "> 1000"). The colours are this mirror's (the layer file's algorithmic
# colour ramp is not readable outside ArcGIS). Upper-inclusive; 0 and nodata
# are transparent in the overviews.
DENSITY_CLASSES = [
    {"max": 10, "label": "above 0 to 10 m/km²", "color": "#fff3b0"},
    {"max": 100, "label": "10 to 100 m/km²", "color": "#fdbf5f"},
    {"max": 250, "label": "100 to 250 m/km²", "color": "#f4733a"},
    {"max": 1000, "label": "250 to 1,000 m/km²", "color": "#c62a2f"},
    {"max": None, "label": "over 1,000 m/km²", "color": "#5c0a2e"},
]
TILE_ATTRIBUTION = ("GRIP4, Meijer et al. (2018), PBL; includes data © OpenStreetMap "
                    "contributors (ODbL)")
