# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
"""Download the two open-data tables /api/route used to query live, and write data/lookups.sql
for the D1 `licenses` and `blocks` tables (migrations/0006_lookups.sql):

- NYS Liquor Authority active licenses in New York County (data.ny.gov 9s3h-dpkz), to find a business by name.
- Every tax block's community district and police precinct, citywide (PLUTO 64uk-42ks).

Socrata took 3-8 s per query in Dec 2026, past the worker's 2.5 s lookup timeout, so license
matches were silently dropped and routing waited on PLUTO. Rerun every week or two:

  uv run scripts/fetch_lookups.py
  npx wrangler d1 execute DB --remote --file data/lookups.sql
"""

from collections import defaultdict
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
LICENSES = "https://data.ny.gov/resource/9s3h-dpkz.json"
PLUTO = "https://data.cityofnewyork.us/resource/64uk-42ks.json"
PAGE = 50_000


def get_all(client: httpx.Client, url: str, params: dict[str, str]) -> list[dict]:
    rows: list[dict] = []
    while True:
        r = client.get(
            url, params={**params, "$limit": str(PAGE), "$offset": str(len(rows))}
        )
        r.raise_for_status()
        page = r.json()
        rows += page
        if len(page) < PAGE:
            return rows


def sql(v: object) -> str:
    if v is None or v == "":
        return "NULL"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main() -> None:
    with httpx.Client(timeout=120) as client:
        lic = get_all(
            client,
            LICENSES,
            {
                "$select": "licensepermitid,dba,legalname,description,actualaddressofpremises,zipcode,expirationdate",
                "$where": "premisescounty='New York'",
                "$order": "licensepermitid",
            },
        )
        lots = get_all(
            client,
            PLUTO,
            {
                "$select": "borough,block,cd,policeprct,count(*) AS n",
                "$group": "borough,block,cd,policeprct",
                "$order": "borough,block",
            },
        )

    lines = ["DELETE FROM licenses;", "DELETE FROM blocks;"]
    seen: set[str] = set()
    for x in lic:
        if not x.get("licensepermitid") or x["licensepermitid"] in seen:
            continue
        seen.add(x["licensepermitid"])
        dba, legal = x.get("dba") or "", x.get("legalname") or ""
        row = [
            x["licensepermitid"],
            dba,
            legal,
            x.get("description"),
            x.get("actualaddressofpremises"),
            x.get("zipcode"),
            (x.get("expirationdate") or "")[:10],
        ]
        lines.append(
            "INSERT INTO licenses (id, dba, legal_name, type, address, zip, expires) VALUES ("
            + ", ".join(sql(v) for v in row)
            + ");"
        )

    # Most common (district, precinct) per block; lots with neither don't vote.
    votes: dict[tuple[str, int], dict[tuple[str | None, str | None], int]] = (
        defaultdict(lambda: defaultdict(int))
    )
    for x in lots:
        if (
            not x.get("borough")
            or not str(x.get("block", "")).isdigit()
            or not (x.get("cd") or x.get("policeprct"))
        ):
            continue
        pct = str(int(x["policeprct"])) if x.get("policeprct") else None
        votes[(x["borough"], int(x["block"]))][(x.get("cd"), pct)] += int(
            x.get("n") or 1
        )
    for (boro, block), v in sorted(votes.items()):
        cd, pct = max(v.items(), key=lambda kv: kv[1])[0]
        lines.append(
            f"INSERT INTO blocks (borough, block, cd, precinct) VALUES ({sql(boro)}, {block}, {sql(cd)}, {sql(pct)});"
        )

    out = ROOT / "data" / "lookups.sql"
    out.write_text("\n".join(lines) + "\n")
    print(f"{len(seen)} licenses, {len(votes)} blocks -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
