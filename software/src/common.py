"""Shared helpers: streaming zipped tables into parquet and normalizing firm names.

norm() and firm_key() repeat pilot/src/followups.py and pilot/src/robustness.py so this
project runs on its own.
"""

import subprocess
from pathlib import Path

import duckdb

TSV = "delim='\t', header=true, quote='\"', all_varchar=true, ignore_errors=true, max_line_size=20000000"
CSV = "header=true, all_varchar=true, ignore_errors=true, null_padding=true, parallel=false"

# legal-form words dropped before comparing firm names
SUFFIXES = ("kabushiki kaisha|kabushikikaisha|kaisha|k k|inc|incorporated|corp|corporation|co|company|ltd|limited|llc|l l c|lp|l p|llp|"
            "plc|gmbh|ag|sa|nv|bv|kk|the|holdings|group")

# First words too generic to identify a firm on their own; a name starting with one of
# these keys on its first two words instead.
GENERIC = """university universite universit universitat universidad institute institut state
national international american united global general first new next one high open universal
advanced applied integrated intelligent innovative interactive digital data information
electronic electronics silicon micro mobile network wireless internet cloud cyber software
media secure smart virtual power quantum research intellectual business medical health board
blue red green alpha delta king west western east eastern north northern south southern
shenzhen beijing shanghai hangzhou dongguan guangzhou guangdong zhejiang suzhou china hong
korea japan nippon cambridge texas california st ip at johnson thomson""".split()


def norm(col: str) -> str:
    return (f"trim(regexp_replace(regexp_replace(regexp_replace(lower({col}), '[^a-z0-9 ]', ' ', 'g'),"
            f" '\\b({SUFFIXES})\\b', ' ', 'g'), ' +', ' ', 'g'))")


# First words shared by unrelated firms, found in the Phase 4 hand check (e.g. Phoenix
# Licensing vs Phoenix Contact, Marathon Patent Group vs Marathon Oil, Ronald A. Katz vs
# other Ronalds). A name starting with one of these keys on its first three words.
COLLIDE = """core ronald phoenix rothschild realtime eclipse marathon express dynamic beacon cedar
shipping pi coding
monument ipg polaris saturn sovereign cdc constellation daedalus bsg location eon be far lone
lighthouse""".split()


# Assignees that hold a lien, not title: agents and trustees for lenders, and the lenders the
# Phase 4 batch-2 review found recording liens as plain assignments. Banks and commercial
# lenders appear as plain assignees for the same reason.
LIEN = (r"\bAS (COLLATERAL |ADMINISTRATIVE |SECURITY |NOTES )?AGENT\b|\bCOLLATERAL AGENT\b|\bAS (INDENTURE )?TRUSTEE\b"
        r"|^WILMINGTON TRUST|^CREDIT SUISSE|^HIGHBRIDGE PRINCIPAL|^KIP [A-Z]+ P1\b|^KPS SPECIAL SITUATIONS"
        r"|\bBANK\b|\bN\.? ?A\.?$|NATIONAL ASSOCIATION|^BANKERS TRUST|TRUST COMPANY AMERICAS|BUSINESS CREDIT"
        r"|^VENTURE LENDING|^HORIZON CREDIT")
# Bank-named firms that do hold title
LIEN_NOT = r"BANK OF INTELLECTUAL PROPERTY|^BANK OF AMERICA CORP"


def firm_key(col: str) -> str:
    """SQL for a firm key: the first word of the normalized name when it is distinctive,
    otherwise the first two words (three for COLLIDE). 'amazon technologies' and 'amazon com'
    both key to 'amazon'."""
    n = norm(col)
    stop = ", ".join(f"'{w}'" for w in GENERIC)
    coll = ", ".join(f"'{w}'" for w in COLLIDE)
    return (f"(CASE WHEN split_part({n}, ' ', 1) IN ({coll}) "
            f"THEN trim(split_part({n}, ' ', 1) || ' ' || split_part({n}, ' ', 2) || ' ' || split_part({n}, ' ', 3)) "
            f"WHEN length(split_part({n}, ' ', 1)) >= 2 "
            f"AND split_part({n}, ' ', 1) NOT IN ({stop}) THEN split_part({n}, ' ', 1) "
            f"ELSE split_part({n}, ' ', 1) || ' ' || split_part({n}, ' ', 2) END)")


def connect(work: Path, name: str = "phase1.duckdb") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(work / name))
    con.execute("SET memory_limit='11GB'; SET preserve_insertion_order=false; SET threads=3")
    return con


def stream(con, zip_path: Path, select: str, where: str, out: Path, opts: str,
           member: str | None = None) -> str:
    """Filter a zipped table through unzip into parquet without unpacking it on disk."""
    if not out.exists():
        cmd = ["unzip", "-p", str(zip_path)] + ([member] if member else [])
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        tmp = out.with_suffix(".tmp.parquet")
        con.execute(f"""
            COPY (SELECT {select} FROM read_csv('/dev/fd/{p.stdout.fileno()}', {opts})
                  WHERE {where}) TO '{tmp}' (FORMAT parquet)
        """)
        p.wait()
        tmp.rename(out)
    return f"read_parquet('{out}')"
