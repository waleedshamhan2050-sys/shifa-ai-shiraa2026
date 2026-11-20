# -*- coding: utf-8 -*-
"""OpenFDA + RxNorm live client for Shifa AI — Phase 1.

Free public APIs, no API keys:
- RxNorm: https://rxnav.nlm.nih.gov/REST/rxcui.json
- OpenFDA Drug Label: https://api.fda.gov/drug/label.json

Uses only the Python standard library (urllib) so it works with no extra
dependencies. When the network is unavailable or any request fails, the
client falls back automatically to the local drug database.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TIMEOUT = 10  # seconds
RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"
OPENFDA_BASE = "https://api.fda.gov/drug/label.json"

_LOCAL_CACHE = None


def _get_json(url):
    """GET a URL and parse the JSON body. Raises on HTTP/network errors."""
    req = urllib.request.Request(url, headers={"User-Agent": "Shifa-AI/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_rxnorm(name):
    """Return the RxCUI (str) for a drug name, or None if not found.

    Calls: GET {RXNORM_BASE}/rxcui.json?name=<name>
    """
    url = RXNORM_BASE + "/rxcui.json?" + urllib.parse.urlencode({"name": name})
    data = _get_json(url)
    ids = data.get("idGroup", {}).get("rxnormId") or []
    return str(ids[0]) if ids else None


def get_drug_label(name):
    """Return the first OpenFDA drug-label record for a drug name, or None.

    Tries a generic-name search first, then a brand-name search.
    Calls: GET {OPENFDA_BASE}?search=openfda.generic_name:"<name>"&limit=1
    """
    for field in ("openfda.generic_name", "openfda.brand_name"):
        params = {"search": '%s:"%s"' % (field, name), "limit": 1}
        url = OPENFDA_BASE + "?" + urllib.parse.urlencode(params)
        try:
            data = _get_json(url)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue  # no match for this field; try the next one
            raise
        results = data.get("results") or []
        if results:
            return results[0]
    return None


def _load_local_drugs():
    global _LOCAL_CACHE
    if _LOCAL_CACHE is None:
        path = Path(__file__).resolve().parent.parent / "data" / "drug_interactions_ar.json"
        with open(path, encoding="utf-8") as f:
            _LOCAL_CACHE = json.load(f)
    return _LOCAL_CACHE


def get_local_fallback(drug_id):
    """Return the local drug record for a drug id, or None if not present."""
    try:
        drugs = _load_local_drugs()["drugs"]
    except (OSError, ValueError, KeyError):
        return None
    for drug in drugs:
        if drug.get("id") == drug_id:
            return drug
    return None


def find_local_by_name(name):
    """Find a local drug by generic name or any brand name (case-insensitive)."""
    needle = (name or "").strip().lower()
    if not needle:
        return None
    try:
        drugs = _load_local_drugs()["drugs"]
    except (OSError, ValueError, KeyError):
        return None
    for drug in drugs:
        if drug.get("name_en", "").lower() == needle:
            return drug
        if any(b.lower() == needle for b in drug.get("brand_names", [])):
            return drug
    return None


def find_interactions(drug_id):
    """Return all local interactions involving a drug id (empty list if none)."""
    try:
        interactions = _load_local_drugs()["interactions"]
    except (OSError, ValueError, KeyError):
        return []
    return [i for i in interactions if i.get("drug_a") == drug_id or i.get("drug_b") == drug_id]


def get_drug_info(name):
    """Best-effort drug info for a name.

    Tries the live APIs first (RxNorm, then OpenFDA); on any network error
    or empty result, falls back automatically to the local database.

    Returns a dict with a "source" field:
      "openfda" — live OpenFDA label (plus "rxcui" when RxNorm resolved)
      "rxnorm"  — RxCUI found, but no OpenFDA label
      "local"   — local database record (offline / not found live)
      "none"    — not found anywhere
    """
    try:
        rxcui = search_rxnorm(name)
    except Exception:
        rxcui = None
    if rxcui:
        try:
            label = get_drug_label(name)
        except Exception:
            label = None
        if label:
            return {"source": "openfda", "name": name, "rxcui": rxcui, "label": label}
        return {"source": "rxnorm", "name": name, "rxcui": rxcui}
    local = find_local_by_name(name)
    if local:
        return {"source": "local", "name": name, "drug": local,
                "interactions": find_interactions(local["id"])}
    return {"source": "none", "name": name}


if __name__ == "__main__":
    import sys

    demo_name = sys.argv[1] if len(sys.argv) > 1 else "aspirin"
    print("RxCUI for %s: %s" % (demo_name, search_rxnorm(demo_name)))
    info = get_drug_info(demo_name)
    print("get_drug_info source:", info["source"])
    if info["source"] == "openfda":
        print("Label brand names:", info["label"].get("openfda", {}).get("brand_name"))
    elif info["source"] == "local":
        print("Local drug:", info["drug"]["name_ar"], "-", info["drug"]["category_ar"])
        print("Local interactions:", len(info["interactions"]))
