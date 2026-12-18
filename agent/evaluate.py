"""Score a run against the answer key.

    python -m agent.evaluate --model gpt-5.4-mini

Three questions, in order of what matters to a clinic:
1. Routing: did each packet land in the right queue?            (status accuracy)
2. Findings: did it raise exactly the right issues?              (reason precision / recall)
3. Transcription: how many fields did the model read correctly?  (field accuracy)
"""
import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FIELDS = [
    "referral.date", "referral.urgency", "referral.specialty", "referral.icd10", "referral.signature_present",
    "referring_provider.name", "referring_provider.npi", "referring_provider.practice", "referring_provider.phone",
    "referring_provider.fax", "patient.first_name", "patient.last_name", "patient.dob", "patient.sex",
    "patient.phone", "patient.city", "patient.zip", "patient.preferred_language",
    "insurance.coverage_type", "insurance.member_id", "insurance.mbi", "insurance.medi_cal_cin", "insurance.auth_number",
    "household.size", "household.monthly_income",
]
GROUP = {"referral": "Referral", "referring_provider": "Provider", "patient": "Patient", "insurance": "Insurance",
         "household": "Financial"}


def get(d, path):
    for k in path.split("."):
        d = (d or {}).get(k) if isinstance(d, dict) else None
    return d


def norm(path, v):
    if v is None or v == "" or v == []:
        return None
    if isinstance(v, list):
        return tuple(sorted(norm(path, i) for i in v))
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).strip()
    if path.endswith(("npi", "mbi", "member_id", "medi_cal_cin", "auth_number", "phone", "fax", "zip", "icd10")):
        return re.sub(r"[\s\-().]", "", s).upper()
    if path.endswith("name") and "provider" in path:
        s = re.sub(r"^dr\.?\s*", "", s, flags=re.I)
        s = re.sub(r",?\s*(md|do)$", "", s, flags=re.I)
    if path.endswith("preferred_language"):
        s = s.lower().replace("mandarin", "").replace("(", "").replace(")", "").strip()
        s = "chinese" if s.startswith("chinese") else s
        return s
    return re.sub(r"\s+", " ", s).casefold().rstrip(".")


def score(model):
    rows = []
    field_hits = Counter()
    field_total = Counter()
    misses = []
    for fp in sorted((ROOT / "results" / model).glob("P*.json")):
        r = json.loads(fp.read_text(encoding="utf-8"))
        t = json.loads((ROOT / f"data/truth/{r['packet_id']}.json").read_text(encoding="utf-8"))
        x = r["extracted"]
        for f in FIELDS:
            tv = norm(f, get(t, f))
            xv = norm(f, get(x, f))
            if tv is None and xv is None:
                continue  # blank on the page and left blank: not counted
            field_total[f] += 1
            if tv == xv:
                field_hits[f] += 1
            else:
                misses.append({"packet": r["packet_id"], "field": f, "truth": get(t, f), "model": get(x, f)})
        pred = sorted(fi["code"] for fi in r["findings"])
        exp = sorted(t["expected"]["reasons"])
        rows.append({"packet": r["packet_id"], "expected": t["expected"]["status"], "predicted": r["queue"],
                     "status_ok": t["expected"]["status"] == r["queue"],
                     "extra_findings": sorted(set(pred) - set(exp)), "missed_findings": sorted(set(exp) - set(pred)),
                     "seconds": r["timing_s"]["total"], "tokens": r["tokens"]})
    exp_total = pred_total = hit = 0
    for r_ in rows:
        t = json.loads((ROOT / f"data/truth/{r_['packet']}.json").read_text(encoding="utf-8"))
        exp = set(t["expected"]["reasons"])
        res = json.loads((ROOT / "results" / model / f"{r_['packet']}.json").read_text(encoding="utf-8"))
        pred = {fi["code"] for fi in res["findings"]}
        exp_total += len(exp)
        pred_total += len(pred)
        hit += len(exp & pred)
    by_group = Counter(), Counter()
    for f in FIELDS:
        g = GROUP[f.split(".")[0]]
        by_group[0][g] += field_hits[f]
        by_group[1][g] += field_total[f]
    summary = {
        "model": model,
        "packets": len(rows),
        "status_accuracy": sum(r_["status_ok"] for r_ in rows) / len(rows),
        "status_correct": sum(r_["status_ok"] for r_ in rows),
        # unsafe = a needed check was skipped: an expected finding missed, or sent to READY when it should not be
        "unsafe_misses": sum(bool(r_["missed_findings"]) or (r_["predicted"] == "READY" and r_["expected"] != "READY") for r_ in rows),
        "finding_recall": hit / exp_total if exp_total else 1.0,
        "finding_precision": hit / pred_total if pred_total else 1.0,
        "field_accuracy": sum(field_hits.values()) / sum(field_total.values()),
        "fields_scored": sum(field_total.values()),
        "field_accuracy_by_group": {g: by_group[0][g] / by_group[1][g] for g in by_group[1]},
        "median_seconds_per_packet": statistics.median(r_["seconds"] for r_ in rows),
        "tokens_total": {k: sum(r_["tokens"][k] for r_ in rows) for k in ("input", "output")},
        "queues_expected": Counter(r_["expected"] for r_ in rows),
        "queues_predicted": Counter(r_["predicted"] for r_ in rows),
    }
    return summary, rows, misses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-5.4-mini")
    a = ap.parse_args()
    summary, rows, misses = score(a.model)
    out = ROOT / "results" / a.model / "eval.json"
    out.write_text(json.dumps({"summary": summary, "packets": rows, "field_misses": misses}, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    s = summary
    print(f"model {s['model']}  packets {s['packets']}")
    print(f"routing accuracy  {s['status_accuracy']:.0%}")
    print(f"finding recall    {s['finding_recall']:.0%}   precision {s['finding_precision']:.0%}")
    print(f"field accuracy    {s['field_accuracy']:.1%} of {s['fields_scored']} fields  {s['field_accuracy_by_group']}")
    print(f"median s/packet   {s['median_seconds_per_packet']:.1f}")
    for r_ in rows:
        if not r_["status_ok"] or r_["extra_findings"] or r_["missed_findings"]:
            print("  ", r_["packet"], r_["expected"], "->", r_["predicted"], "extra", r_["extra_findings"], "missed", r_["missed_findings"])
    for m in misses:
        print("   field miss", m)


if __name__ == "__main__":
    main()
