-- Local copies of two open-data lookups that were too slow to call while a resident waits
-- (3-8 s each from Socrata in Dec 2026). Filled by scripts/fetch_lookups.py.

-- NYS Liquor Authority active licenses in New York County (data.ny.gov 9s3h-dpkz).
CREATE TABLE IF NOT EXISTS licenses (
  id TEXT PRIMARY KEY,   -- licensepermitid
  dba TEXT,
  legal_name TEXT,
  type TEXT,             -- description, e.g. "On Premises Liquor"
  address TEXT,          -- actualaddressofpremises
  zip TEXT,
  expires TEXT           -- YYYY-MM-DD
);

-- Community district and police precinct of every tax block, citywide (PLUTO 64uk-42ks).
-- A block never spans two districts; when PLUTO's lots disagree, the most common pair wins.
CREATE TABLE IF NOT EXISTS blocks (
  borough TEXT NOT NULL, -- MN, BX, BK, QN, SI
  block INTEGER NOT NULL,
  cd TEXT,
  precinct TEXT,
  PRIMARY KEY (borough, block)
);
