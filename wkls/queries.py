"""
SQL query templates for wkls.

This module contains all SQL queries used by the wkls library for querying
the Overture Maps dataset via SedonaDB.
"""


def _normalized(column: str) -> str:
    """SQL form of ``core._normalize_name``: lowercase letters and digits only.

    Lookup, search, ``dir()`` and suggestions all use it, so a name that one
    of them prints is a name that the others accept.
    """
    return rf"LOWER(REGEXP_REPLACE({column}, '[^\pL\pM\pN]', '', 'g'))"


# Initialization query for SedonaDB
INITIALIZATION = """
    SET datafusion.execution.parquet.pushdown_filters = true
"""

# --- Resolution queries (for resolving location chains) ---

# Column sets for the two query modes.
# _resolve() queries the local `wkls` table (metadata only).
# to_arrow_table() queries `overture` (all Overture columns + WKB geometry).
METADATA_COLUMNS = "id, country, region, subtype, name_primary, name_en, parent_id"
GEOMETRY_COLUMNS = "* EXCLUDE(geometry), ST_AsBinary(geometry) AS geometry"

COUNTRY_DEPENDENCY = f"""
    SELECT {{columns}} FROM {{table}}
    WHERE subtype IN ('country', 'dependency')
      AND (
        country ILIKE $country
        OR {_normalized("name_en")} = $country
        OR {_normalized("name_primary")} = $country
      )
"""

REGION = f"""
    SELECT {{columns}} FROM {{table}}
    WHERE country ILIKE $country
      AND subtype = 'region'
      AND (
        region ILIKE $region
        OR {_normalized("name_en")} = $region_name
        OR {_normalized("name_primary")} = $region_name
      )
"""

COUNTRY_LOOKUP = f"""
    SELECT DISTINCT country AS iso
    FROM wkls
    WHERE subtype IN ('country', 'dependency')
      AND (
        country ILIKE $identifier
        OR {_normalized("name_en")} = $identifier
        OR {_normalized("name_primary")} = $identifier
      )
    LIMIT 1
"""

COUNTRY_HAS_REGIONS = """
    SELECT * FROM wkls
    WHERE country = $country
      AND subtype = 'region'
      LIMIT 1
"""

REGION_LOOKUP = f"""
    SELECT DISTINCT region AS iso
    FROM wkls
    WHERE country = $country
      AND subtype = 'region'
      AND (
        region ILIKE $identifier
        OR {_normalized("name_en")} = $name
        OR {_normalized("name_primary")} = $name
      )
    LIMIT 1
"""

ROW_BY_ID = """
    SELECT id, country, region, subtype, name_primary, name_en, parent_id
    FROM wkls
    WHERE id = $row_id
    LIMIT 1
"""

# Children of a resolved row (4-level chain parent narrower).
# Matches by parent_id AND location name. parent_id self-references
# another row's ``id`` within the bundled metadata.
CHILDREN_BY_PARENT = f"""
    SELECT {{columns}} FROM {{table}}
    WHERE parent_id = $parent_id
      AND (
        {_normalized("name_primary")} = $name
        OR {_normalized("name_en")} = $name
      )
"""

CITY = f"""
    SELECT {{columns}} FROM {{table}}
    WHERE country ILIKE $country
      AND region ILIKE $region
      AND subtype IN ('county', 'locality', 'localadmin')
      AND (
        {_normalized("name_primary")} = $city
        OR
        {_normalized("name_en")} = $city
    )
"""

CITY_NO_REGION = f"""
    SELECT {{columns}} FROM {{table}}
    WHERE country ILIKE $country
      AND subtype IN ('county', 'locality', 'localadmin')
      AND (
        {_normalized("name_primary")} = $city
        OR
        {_normalized("name_en")} = $city
    )
"""

# --- Suggestion queries (for "did you mean" feature) ---

# For country-level suggestions (bidirectional prefix match on ISO codes)
SUGGEST_COUNTRY = """
    SELECT DISTINCT LOWER(country) as chainable_name
    FROM wkls
    WHERE subtype = 'country'
      AND (
        LOWER(country) LIKE $search_term || '%'
        OR $search_term LIKE LOWER(country) || '%'
      )
    ORDER BY chainable_name ASC
    LIMIT {limit}
"""

# For region-level suggestions (bidirectional prefix match on region codes)
SUGGEST_REGION = """
    SELECT DISTINCT LOWER(SPLIT_PART(region, '-', 2)) as chainable_name
    FROM wkls
    WHERE country = $country
      AND subtype = 'region'
      AND (
        LOWER(SPLIT_PART(region, '-', 2)) LIKE $search_term || '%'
        OR $search_term LIKE LOWER(SPLIT_PART(region, '-', 2)) || '%'
      )
    ORDER BY chainable_name ASC
    LIMIT {limit}
"""

# Common expression for normalizing names to chainable format.
# Used by city-level suggestions, dir() queries, and search().
_CHAINABLE_NAME_EXPR = _normalized("COALESCE(name_en, name_primary)")

# --- dir() queries (for Wkl.__dir__ introspection) ---

# Root dir(): ISO codes and normalized names for countries and dependencies.
DIR_COUNTRIES = f"""
    SELECT DISTINCT
      LOWER(country)          AS iso,
      {_CHAINABLE_NAME_EXPR}  AS name
    FROM wkls
    WHERE subtype IN ('country', 'dependency')
"""

# One-shot seeds for `_country_info`. Returns every country identifier
# (ISO + normalized name); a second query lists the isos with region
# rows. Merged in Python because SedonaDB rejects ``IN (subquery)``.
# Populated once at module import so ``_lookup_country`` hits the cache
# for every valid input instead of firing two queries per access — a
# big win on introspection paths (``help(wkls)`` fans to ~438 inputs).
COUNTRY_INFO_SEED = f"""
    SELECT DISTINCT
      country                 AS iso,
      {_CHAINABLE_NAME_EXPR}  AS name
    FROM wkls
    WHERE subtype IN ('country', 'dependency')
"""

COUNTRY_INFO_SEED_WITH_REGIONS = """
    SELECT DISTINCT country AS iso
    FROM wkls
    WHERE subtype = 'region'
"""

# Country-level dir(): ISO suffixes and normalized names for one country's regions.
DIR_REGIONS = f"""
    SELECT DISTINCT
      LOWER(SPLIT_PART(region, '-', 2)) AS iso,
      {_CHAINABLE_NAME_EXPR}            AS name
    FROM wkls
    WHERE country = $country
      AND subtype = 'region'
"""

# --- search() queries ---
# Each level scans all entities in its chain scope (any subtype), matching
# the query substring against name_primary and name_en.

# Normalized-name match on both sides, so users can search with the same form they'd type in dot-access
# (e.g. ``search("sanfrancisco")`` finds "San Francisco"). The query is
# pre-normalized in Python before substitution.
_SEARCH_NAME_MATCH = (
    f"{_normalized('name_primary')} LIKE '%' || $query || '%'\n"
    f"      OR {_normalized('name_en')} LIKE '%' || $query || '%'"
)

SEARCH_ROOT = f"""
    SELECT DISTINCT id, country, region, subtype, name_primary, name_en, parent_id
    FROM wkls
    WHERE {_SEARCH_NAME_MATCH}
    ORDER BY COALESCE(name_en, name_primary) ASC
"""

SEARCH_COUNTRY = f"""
    SELECT DISTINCT id, country, region, subtype, name_primary, name_en, parent_id
    FROM wkls
    WHERE country = $country
      AND (
        {_SEARCH_NAME_MATCH}
      )
    ORDER BY COALESCE(name_en, name_primary) ASC
"""

SEARCH_REGION = f"""
    SELECT DISTINCT id, country, region, subtype, name_primary, name_en, parent_id
    FROM wkls
    WHERE country = $country
      AND region = $region
      AND (
        {_SEARCH_NAME_MATCH}
      )
    ORDER BY COALESCE(name_en, name_primary) ASC
"""

# Narrowing search on a result-mode Wkl: filter rows in an already-
# resolved DataFrame (registered as a temp view) by the same
# normalized name match. Lets callers chain ``.search()`` calls to
# progressively narrow results.
SEARCH_WITHIN_VIEW = f"""
    SELECT * FROM {{view_name}}
    WHERE {_SEARCH_NAME_MATCH}
    ORDER BY COALESCE(name_en, name_primary) ASC
"""

# For city-level suggestions (Levenshtein fuzzy matching)
# Use {region_filter} = "AND region = $region" or "" for countries without regions
SUGGEST_CITY = f"""
    SELECT DISTINCT
           {_CHAINABLE_NAME_EXPR} as chainable_name,
           CASE
             WHEN {_CHAINABLE_NAME_EXPR} = $search_term THEN 0
             WHEN {_CHAINABLE_NAME_EXPR} LIKE $search_term || '%' THEN 1
             WHEN {_CHAINABLE_NAME_EXPR} LIKE '%' || $search_term || '%' THEN 2
             ELSE levenshtein({_CHAINABLE_NAME_EXPR}, $search_term) + 10
           END as distance
    FROM wkls
    WHERE country = $country
      {{region_filter}}
      AND subtype IN ('county', 'locality', 'localadmin')
    ORDER BY distance ASC, chainable_name ASC
    LIMIT {{limit}}
"""
