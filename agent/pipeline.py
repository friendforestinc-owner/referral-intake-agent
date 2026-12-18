"""Run the whole intake pipeline over a folder of faxed packets.

    python -m agent.pipeline --model gpt-5.4-mini [--only P01,P02] [--workers 4]

For each packet: extract (vision model) -> check + route (rules) -> draft follow-up (model).
Writes results/<model>/Pxx.json and results/<model>/run.json.
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

from agent.extract import extract
from agent.followup import draft
from agent.rules import QUEUE_LABEL, check, resolve_coverage, route

ROOT = Path(__file__).resolve().parents[1]


def received_date(pid):
    # The fax header carries the receive timestamp; in production it comes from the fax server's metadata.
    return json.loads((ROOT / f"data/truth/{pid}.json").read_text(encoding="utf-8"))["received_date"]


def answer_key_extract(pid):
    """--dry-run: use the answer key as a perfect extraction, so the rules can be run with no API key."""
    t = json.loads((ROOT / f"data/truth/{pid}.json").read_text(encoding="utf-8"))
    x = {k: t[k] for k in ("referral", "referring_provider", "patient", "insurance", "household")}
    return {**x, "low_confidence_fields": [], "notes": "answer key"}, 0.0, {"input_tokens": 0, "output_tokens": 0}


def process(path, model, client):
    pid = path.stem
    t0 = time.time()
    x, t_extract, u1 = answer_key_extract(pid) if client is None else extract(path, model, client)
    t1 = time.time()
    findings = check(x, received_date(pid))
    queue = route(findings)
    rule_notes = [n for n in [resolve_coverage(x)[1]] if n]
    t2 = time.time()
    drafts, u2 = ([], {"input_tokens": 0, "output_tokens": 0}) if client is None else draft(queue, x, findings, model, client)
    t3 = time.time()
    return {
        "packet_id": pid, "model": model, "queue": queue, "queue_label": QUEUE_LABEL[queue],
        "findings": findings, "rule_notes": rule_notes, "extracted": x, "drafts": drafts,
        "timing_s": {"extract": round(t_extract, 2), "rules": round(t2 - t1, 4), "draft": round(t3 - t2, 2), "total": round(t3 - t0, 2)},
        "tokens": {"input": u1["input_tokens"] + u2["input_tokens"], "output": u1["output_tokens"] + u2["output_tokens"]},
    }


def rerun_rules(folder):
    """Re-apply the rules to a saved run (no API calls). Drafts are kept; re-run the pipeline if a queue changes."""
    for fp in sorted(folder.glob("P*.json")):
        r = json.loads(fp.read_text(encoding="utf-8"))
        findings = check(r["extracted"], received_date(r["packet_id"]))
        q = route(findings)
        if q != r["queue"]:
            print(r["packet_id"], "queue changed", r["queue"], "->", q, "(draft is stale; re-run this packet)")
        r.update(findings=findings, queue=q, queue_label=QUEUE_LABEL[q],
                 rule_notes=[n for n in [resolve_coverage(r["extracted"])[1]] if n])
        fp.write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")


def redraft(folder, model):
    """Regenerate only the drafted messages for a saved run (keeps its extraction)."""
    client = OpenAI()
    def one(fp):
        r = json.loads(fp.read_text(encoding="utf-8"))
        t0 = time.time()
        r["drafts"], _ = draft(r["queue"], r["extracted"], r["findings"], model, client)
        r["timing_s"]["draft"] = round(time.time() - t0, 2)
        r["timing_s"]["total"] = round(r["timing_s"]["extract"] + r["timing_s"]["rules"] + r["timing_s"]["draft"], 2)
        fp.write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, sorted(folder.glob("P*.json"))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-5.4-mini")
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", help="results folder name (default: model name)")
    ap.add_argument("--redraft", action="store_true", help="regenerate drafted messages only")
    ap.add_argument("--rules-only", action="store_true", help="re-apply rules to a saved run, no API calls")
    ap.add_argument("--dry-run", action="store_true", help="no API calls: answer key as extraction, no drafts")
    a = ap.parse_args()
    if a.redraft:
        redraft(ROOT / "results" / (a.tag or a.model), a.model)
        return
    if a.rules_only:
        rerun_rules(ROOT / "results" / (a.tag or a.model))
        return
    if a.dry_run:
        a.model = "dry-run"
    packets = sorted((ROOT / "data/packets").glob("P*.pdf"))
    if a.only:
        keep = set(a.only.split(","))
        packets = [p for p in packets if p.stem in keep]
    out = ROOT / "results" / (a.tag or a.model)
    out.mkdir(parents=True, exist_ok=True)
    client = None if a.dry_run else OpenAI()
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(lambda p: process(p, a.model, client), packets):
            (out / f"{r['packet_id']}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"{r['packet_id']}  {r['queue']:16} {r['timing_s']['total']:5.1f}s  {[f['code'] for f in r['findings']]}")
    wall = time.time() - t0
    (out / "run.json").write_text(json.dumps({"model": a.model, "packets": len(packets), "wall_clock_s": round(wall, 1),
                                              "workers": a.workers, "run_at": time.strftime("%Y-%m-%d %H:%M")}, indent=2),
                                  encoding="utf-8")
    print(f"done: {len(packets)} packets in {wall:.1f}s wall clock")


if __name__ == "__main__":
    main()
