# wkls: Well-Known Locations

[![PyPI version](https://img.shields.io/pypi/v/wkls.svg)](https://pypi.org/project/wkls/)
[![PyPI downloads](https://img.shields.io/pypi/dm/wkls.svg)](https://pypi.org/project/wkls/)
[![Python versions](https://img.shields.io/pypi/pyversions/wkls.svg)](https://pypi.org/project/wkls/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![CI](https://github.com/wherobots/wkls/actions/workflows/run_tests.yaml/badge.svg)](https://github.com/wherobots/wkls/actions/workflows/run_tests.yaml)

`wkls` gives you administrative boundaries — countries, regions, counties, and cities — in one line of Python.

```python
import wkls

wkls.us.ca.sanfrancisco.wkt()
# "MULTIPOLYGON (((-122.5279985 37.8155806...)))"
```

- Chainable attribute access by ISO code *or* English name (`wkls.us.ca.sanfrancisco`, `wkls.india.maharashtra`)
- `.search("query")` at any chain level — scoped to the current subtree
- Precise geometries from [Overture Maps Foundation](https://overturemaps.org/) — no bounding boxes, no shapefiles
- Outputs boundaries in WKT, WKB, or GeoJSON
- Bulk export to `pyarrow.Table` with all Overture Maps columns via `.to_arrow_table()`
- Zero configuration — no API keys, no downloads, no setup
- Automatically uses the latest Overture Maps release

## Installation

```bash
pip install wkls
```

## Usage

### Countries, regions, counties, and cities

Chain up to 3 levels: **country** → **region** → **county or city**.

```python
import wkls

wkls.us.wkt()                  # United States
wkls.us.ca.wkt()               # California
wkls.us.ca.sanfrancisco.wkt()  # San Francisco
```

Every level accepts an [ISO 3166-1 alpha-2](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code
*or* the English name (lowercase, spaces removed):

```python
wkls.india.maharashtra.wkt()   # country name + region name
wkls.us.oregon                 # sidesteps the `or` keyword collision
wkls.us.or_                    # or add a trailing underscore; underscores are ignored
wkls.austria.burgenland        # sidesteps numeric region suffixes (AT-1)
wkls.uk                        # the colloquial codes uk, usa and uae resolve too
```

If you prefer explicit instantiation over the module singleton:

```python
from wkls import Wkl
wkl = Wkl()
wkl.us.ca.sanfrancisco.wkt()
```

### Geometry formats

```python
wkls.de.wkt()      # Well-Known Text string
wkls.de.wkb()      # Well-Known Binary bytes
wkls.de.geojson()  # GeoJSON string
```

### Exploring the dataset

Listing methods scope to the current chain, all the way up to the dataset root:

```python
wkls.countries()       # all countries
wkls.dependencies()    # all dependencies
wkls.regions()         # every region worldwide
wkls.counties()        # every county worldwide
wkls.cities()          # every city worldwide

wkls.us.regions()      # regions in the US
wkls.us.counties()     # every county in the US
wkls.us.cities()       # every city in the US

wkls.us.ca.counties()  # counties in California
wkls.us.ca.cities()    # cities in California
```

`dir(wkls)` and `dir(wkls.us)` list every attribute that resolves at that
level — both ISO codes and English names — for interactive exploration
and tab completion.

### Search

`.search(query)` finds every row whose name contains the query substring.
Scope narrows with chain depth:

```python
wkls.search("san francisco")        # anywhere in the dataset
wkls.us.search("san francisco")     # anywhere in the US
wkls.us.ca.search("san francisco")  # anywhere in California
```

Results come back as a `Wkl` — the same type every other access returns.
Use `len()`, slicing, or `.to_dicts()` for
inspection, or `.wkt()` / `.wkb()` / `.geojson()` on a single-row
result to fetch geometry in one step. `.to_dicts()` is the easiest
way to iterate rows in plain Python:

```python
non_us = [r for r in wkls.search("franklin").to_dicts() if r["country"] != "US"]
```

`search()` raises `TypeError` for a non-string query and `ValueError` for an
empty query or when the chain itself matched nothing (with the same "did you
mean" hint as the chain's repr). A valid scope with no match returns an empty
`Wkl`.

### Resolving ambiguity

Some locations share names. 18 Pennsylvania townships are named "Franklin";
"York" in PA matches both a locality and a county. When a chain resolves
to more than one row, geometry methods raise `AmbiguousLocationError`
rather than silently picking one — and the error message lists
copy-pasteable chains to run next. The error's `.candidates` holds the
matching rows as a `Wkl`, so code can inspect them with `.to_dicts()` instead
of parsing the message.

Dot access is strictly admin-hierarchy. One way to narrow is via the
chain; one escape hatch covers everything else.

**4-level parent narrower** — name the parent in the chain:

```python
wkls.us.pa.adamscounty.franklin.wkt()   # Franklin township in Adams County
```

**Intermediate ambiguity** — if the *middle* of a chain is ambiguous
(e.g. `wkls.us.pa.york` matches both a locality and a county), use
the unambiguous full normalized name of the intermediate row:

```python
wkls.us.pa.york.wkt()                   # raises — ambiguous
wkls.us.pa.yorkcounty.franklin.wkt()    # ✓ pick the County, then drill
```

**`by_id()` escape hatch** — when no dot path can narrow, pick by UUID.
The ambiguity error lists each candidate's id as a literal
`wkls.by_id('...').wkt()` line so you can copy-paste directly:

```python
wkls.by_id('273bc9a0-96a1-402c-992c-84f5c2f212cb').wkt()
```

### Navigating the hierarchy

Dots go down the tree; `.parent` goes up:

```python
wkls.us.ca.sanfrancisco.parent          # California
wkls.us.ca.sanfrancisco.parent.parent   # United States
```

Every single-row `Wkl` has a `.path` that leads back to the same place:

```python
wkls.us.ca.sanfrancisco.path            # 'wkls.us.ca.sanfrancisco'

resolved = wkls.us.ca.search("oakland")
resolved.path                            # 'wkls.us.ca.alamedacounty.oakland'
eval(resolved.path).wkt() == resolved.wkt()   # True
```

Paths keep accents and non-Latin letters (`wkls.de.by.würzburg`). When names
alone cannot tell two places apart, `.path` is `wkls.by_id('<uuid>')`.

### Pinning an Overture version

`wkls` auto-detects the latest Overture Maps release. To pin a specific version:

```python
wkls.overture_releases()  # list currently available versions
wkls.configure(overture_version="2026-09-23.0")
wkls.overture_version()   # current version
```

Or set the `WKLS_OVERTURE_VERSION` environment variable:

```bash
export WKLS_OVERTURE_VERSION=2026-09-23.0
```

Priority: `configure()` > environment variable > auto-detect.

Auto-detect skips a release whose divisions files are still uploading (a new
release lists on S3 minutes before its data is complete) and uses the one
before it. If the chosen release has no row for a resolved id, the geometry
call retries in the release the bundled metadata was built from, since a
small share of ids change between releases.

Overture retains only the 2 most recent releases on S3, so long-lived
pins eventually become invalid. Use `overture_releases()` to check
what's currently available.

### Handoff to your engine (`to_arrow_table`)

When you need more than admin-boundary lookup — filtering, joins,
spatial analysis — escape to a `pyarrow.Table` with the full Overture
Maps schema:

```python
tbl = wkls.us.ca.cities().to_arrow_table()
```

The table includes all Overture Maps columns (`id`, `country`, `region`,
`subtype`, `names`, `sources`, `admin_level`, `bbox`, etc.) plus a
`geometry` column typed as GeoArrow WKB with `OGC:CRS84` CRS. Hand it
to any Arrow-aware engine:

```python
ctx.create_data_frame(tbl)
```

For metadata-only inspection (no geometry fetch), use `.to_dicts()`:

```python
[r for r in wkls.search("franklin").to_dicts() if r["country"] != "US"]
```

## How it works

`wkls` resolves locations in two stages:

1. **Metadata resolution** — your chained attributes are matched against a
   bundled metadata table (country by ISO code, region by code suffix, county
   or city by name). No geometry is loaded at this stage.

2. **Geometry fetch** — when you call `.wkt()`, `.wkb()`, or `.geojson()`, the geometry is
   fetched from Overture Maps GeoParquet on S3 via
   [Apache SedonaDB](https://sedona.apache.org/sedonadb/).

### Troubleshooting

**`ArrowKeyError: Attempted to register factory for scheme 'file'`** from
pyarrow or GeoPandas after `import wkls`. SedonaDB 0.4 and later load a GDAL
shared library when imported, and Homebrew and conda GDAL builds link their
own Arrow, which conflicts with pyarrow's. wkls warns at import when this has
happened. Fix: `pip install pyogrio` (or rasterio); SedonaDB then uses the GDAL
bundled in that wheel.

## Contributing

We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details on how to get started, development setup, and submission guidelines.

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.
`wkls` includes, references, and leverages data from the "Divisions" theme of [Overture](https://overturemaps.org), from Overture Maps Foundation:

 * © OpenStreetMap contributors. Available under the [Open Database License](https://www.openstreetmap.org/copyright).
 * [geoBoundaries](https://www.geoboundaries.org/). Available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
 * [Esri Community Maps contributors](https://communitymaps.arcgis.com/home/). Available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
 * [Land Information New Zealand (LINZ)](https://www.linz.govt.nz/). Available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Acknowledgments

- [Overture Maps Foundation](https://overturemaps.org/) for providing high-quality, open geospatial data.
- [AWS Open Data Registry](https://registry.opendata.aws/) for hosting the dataset.
- [Apache SedonaDB](https://sedona.apache.org/sedonadb/) for the high-performance, single-node spatial query and analytics engine.
