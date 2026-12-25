"""Optional public ECOD/CATH boundaries and local author-numbered region input.

Only fetch_domains can contact RCSB. A local structure is never an argument to
that function. Source names and proposed biological functions are not requested.
"""

from __future__ import annotations

import json
import re
import ssl
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request

import certifi
import numpy as np

from .cif import StructureError
from .deliver import _accession, cache, urlopen

URL = "https://data.rcsb.org/graphql"
QUERY = """
{entries(entry_ids:IDS){
  rcsb_id
  polymer_entities{polymer_entity_instances{
    rcsb_polymer_entity_instance_container_identifiers{asym_id auth_asym_id}
    rcsb_polymer_instance_feature{type feature_positions{beg_seq_id end_seq_id}}
  }}
}}
"""
MAX_BYTES = 8 * 1024 * 1024
MAX_GROUPS = 128
CHAIN = re.compile(r"[A-Za-z0-9_.-]{1,32}")
SPAN = re.compile(r"(-?\d{1,8})(?:\s*[-–]\s*(-?\d{1,8}))?")


def _clean(groups):
    """Resolve fragments before numbering, retaining discontinuous domains."""
    pieces = []
    for i, group in enumerate(groups):
        if not group or any(
            type(a) is not int or type(b) is not int or a < 1 or b < a for a, b in group
        ):
            continue
        # An isolated five-residue match is too small for an independent domain.
        # A short segment in a longer discontinuous domain still belongs to it.
        if sum(b - a + 1 for a, b in group) <= 5:
            continue
        pieces.extend((a, -b, i) for a, b in group)
    ordered = []
    # Longest first at equal starts. Fully contained matches add no boundary.
    for lo, neg_hi, i in sorted(pieces):
        hi = -neg_hi
        if ordered:
            start, end, j = ordered[-1]
            if hi <= end:
                continue
            if i == j and lo <= end + 1:
                ordered[-1] = (start, hi, i)
                continue
            if lo <= end:
                # Keep both neighbouring regions at a short overlap, e.g.
                # 177–237 and 234–342 become 177–235 and 236–342.
                split = (lo + end) // 2
                ordered[-1] = (start, split, j)
                lo = split + 1
        ordered.append((lo, hi, i))
    result = {}
    for start, end, i in ordered:
        result.setdefault(i, []).append([start, end])
    return list(result.values()) if len(result) <= MAX_GROUPS else []


def _decode(raw, key):
    """Read label-chain intervals only, including on a cache hit."""
    payload = json.loads(raw)
    if payload.get("errors"):
        raise ValueError("Incomplete boundary response.")
    (entry,) = payload["data"]["entries"]
    if _accession(entry["rcsb_id"])[1] != key:
        raise ValueError("Unexpected boundary accession.")
    result = {}
    for entity in entry["polymer_entities"] or ():
        for instance in entity["polymer_entity_instances"] or ():
            ids = instance["rcsb_polymer_entity_instance_container_identifiers"]
            label, author = ids["asym_id"], ids["auth_asym_id"]
            if not CHAIN.fullmatch(label) or not CHAIN.fullmatch(author):
                continue
            matches = {"ECOD": [], "CATH": []}
            for item in instance["rcsb_polymer_instance_feature"] or ():
                if item["type"] in matches:
                    matches[item["type"]].append(
                        [
                            (p.get("beg_seq_id"), p.get("end_seq_id"))
                            for p in item["feature_positions"] or ()
                        ]
                    )
            # Avoid mixing independent classifications in one chain.
            for source, features in matches.items():
                groups = _clean(features)
                if groups:
                    result[label] = {
                        "author": author,
                        "source": source,
                        "groups": groups,
                    }
                    break
    return result


def fetch_domains(pdb, *, checkpoint=lambda stage: None, offline=False):
    """Return optional public label-numbered boundaries after an explicit fetch.

    Malformed or unavailable annotations leave the coordinate download usable.
    Cancellation exceptions raised by checkpoint must propagate to Studio.
    """
    _, key = _accession(pdb)
    path = cache() / f"{key}.boundaries.json"
    invalid = (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError)
    if path.is_file():
        checkpoint(f"Using cached residue boundaries for {key}…")
        try:
            if path.stat().st_size <= MAX_BYTES:
                return _decode(path.read_bytes(), key)
        except invalid:
            pass
    if offline:
        return {}
    checkpoint(f"Checking RCSB residue boundaries for {key}…")
    query = QUERY.replace("IDS", json.dumps([key]))
    request = Request(
        URL,
        data=json.dumps({"query": query}).encode(),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "structure-fetch/1.0",
        },
    )
    try:
        context = ssl.create_default_context(cafile=certifi.where())
        with urlopen(request, timeout=8, context=context) as reply:
            raw = reply.read(MAX_BYTES + 1)
    except HTTPError as error:
        error.close()
        return {}
    except (OSError, HTTPException):
        return {}
    if len(raw) > MAX_BYTES:
        return {}
    checkpoint("Matching residue boundaries to coordinates…")
    try:
        features = _decode(raw, key)
    except invalid:
        return {}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(
                dir=path.parent, suffix=".part", delete=False
            ) as part:
                temporary = Path(part.name)
                part.write(raw)
            temporary.replace(path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    except OSError:
        pass  # A read-only cache must not discard the drawing.
    return features


def regions(model, features):
    """Translate automatic boundaries on a single polymer in assembly 1.

    The observed label-to-author correspondence may change within a chain.
    Split at the change instead of applying a global offset or inferring
    unobserved endpoints. Keep the internal positions for projection.
    """
    if not features or model.position is None:
        return []
    active = model.polymer & (model.position > 0)
    if model.assemblies:
        labels = {k for chains, *_ in model.assemblies.get("1", ()) for k in chains}
        active &= np.isin(model.asym, list(labels))
    labels = np.unique(model.asym[active])
    if len(labels) != 1:
        return []
    record = features.get(str(labels[0]))
    if not record or not np.all(model.chain[active] == record["author"]):
        return []
    pos, first = np.unique(model.position[active], return_index=True)
    author = model.seq[active][first]
    result = []
    covered = np.zeros(len(pos), dtype=bool)
    for intervals in record["groups"]:
        spans = []
        positions = []
        for lo, hi in intervals:
            indices = np.flatnonzero((pos >= lo) & (pos <= hi))
            if not len(indices):
                continue
            covered[indices] = True
            jumps = np.flatnonzero(np.diff(author[indices] - pos[indices])) + 1
            for segment in np.split(indices, jumps):
                a, b = segment[0], segment[-1]
                spans.append([int(author[a]), int(author[b])])
                positions.append([int(pos[a]), int(pos[b])])
        if spans:
            result.append(
                {
                    "chain": record["author"],
                    "name": f"Region {len(result) + 1}",
                    "spans": spans,
                    "positions": positions,
                }
            )
    return [] if len(result) == 1 and covered.all() else result


def manual_ranges(text):
    """One group per line or semicolon. Commas join segments in a region."""
    if not isinstance(text, str) or len(text) > 4096:
        raise StructureError("Use at most 4096 characters for author ranges.")
    result = []
    used = {}
    for row in re.split(r"[;\n]", text):
        if not row.strip():
            continue
        chain, sep, ranges = row.partition(":")
        chain = chain.strip()
        if not sep or not CHAIN.fullmatch(chain) or len(result) >= MAX_GROUPS:
            raise StructureError(
                "Use up to 128 regions, e.g. A:1-60,90-105; A:106-170."
            )
        spans = []
        for segment in ranges.split(","):
            match = SPAN.fullmatch(segment.strip())
            if not match:
                raise StructureError(
                    "Use author numbers, e.g. A:1-60,90-105; A:106-170."
                )
            lo = int(match[1])
            hi = int(match[2] or match[1])
            if lo > hi or any(lo <= b and hi >= a for a, b in used.get(chain, ())):
                raise StructureError(
                    f"Use ascending non-overlapping ranges on chain {chain}."
                )
            spans.append([lo, hi])
            used.setdefault(chain, []).append((lo, hi))
        result.append(
            {"chain": chain, "name": f"Region {len(result) + 1}", "spans": spans}
        )
    return result
