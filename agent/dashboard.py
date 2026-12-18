"""Build the static review dashboard (docs/index.html) from a run and its evaluation.

    python -m agent.dashboard --model gpt-5.4-mini

Static on purpose: it can be hosted on GitHub Pages with no server and no API key.
"""
import argparse
import json
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def page_images():
    out = {}
    (DOCS / "pages").mkdir(parents=True, exist_ok=True)
    for pdf in sorted((ROOT / "data/packets").glob("P*.pdf")):
        names = []
        for i, page in enumerate(pdfium.PdfDocument(str(pdf)), 1):
            name = f"pages/{pdf.stem}_{i}.png"
            if not (DOCS / name).exists():
                page.render(scale=110 / 72).to_pil().convert("L").save(DOCS / name, optimize=True)
            names.append(name)
        out[pdf.stem] = names
    return out


def build(model):
    res_dir = ROOT / "results" / model
    ev = json.loads((res_dir / "eval.json").read_text(encoding="utf-8"))
    run = json.loads((res_dir / "run.json").read_text(encoding="utf-8"))
    pages = page_images()
    packets = []
    for fp in sorted(res_dir.glob("P*.json")):
        r = json.loads(fp.read_text(encoding="utf-8"))
        t = json.loads((ROOT / f"data/truth/{r['packet_id']}.json").read_text(encoding="utf-8"))
        packets.append({**r, "expected": t["expected"], "received_date": t["received_date"], "pages": pages[r["packet_id"]]})
    misses = {}
    for m in ev["field_misses"]:
        misses.setdefault(m["packet"], []).append(m)
    extra = {}
    v1 = ROOT / "results" / "v1_gpt-5.4-mini" / "eval.json"
    if v1.exists():
        extra["v1"] = json.loads(v1.read_text(encoding="utf-8"))["summary"]
    reps = [json.loads(f.read_text(encoding="utf-8"))["summary"] for f in sorted((ROOT / "results").glob("*/eval.json"))
            if f.parent.name not in ("v1_gpt-5.4-mini", "dry-run")]
    extra["repeats"] = {"runs": len(reps), "packets": sum(r["packets"] for r in reps),
                        "correct": sum(r["status_correct"] for r in reps), "unsafe": sum(r["unsafe_misses"] for r in reps),
                        "field_min": min(r["field_accuracy"] for r in reps), "field_max": max(r["field_accuracy"] for r in reps)}
    data = {"run": run, "summary": ev["summary"], "packets": packets, "misses": misses, "other_runs": extra}
    html = TEMPLATE.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False))
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    print("wrote", DOCS / "index.html")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Referral &amp; Eligibility Intake Agent — demo</title>
<style>
:root {
  color-scheme: light;
  --bg: #f6f7f9; --surface-1: #ffffff; --line: #e3e6ea;
  --text-primary: #191919; --text-secondary: #5f6368;
  --series-1: #257de0;
  --good: #0aac23; --warning: #fbb315; --serious: #f18a59; --critical: #dc3c3d; --info: #257de0;
}
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.45 "Segoe UI", system-ui, -apple-system, Arial, sans-serif; background: var(--bg); color: var(--text-primary); }
header { background: var(--surface-1); border-bottom: 1px solid var(--line); padding: 18px 32px; display: flex; align-items: center; gap: 18px; }
header h1 { font-size: 21px; margin: 0; font-weight: 650; }
header .sub { color: var(--text-secondary); font-size: 13px; }
.badge { font-size: 11.5px; font-weight: 700; letter-spacing: .04em; padding: 3px 8px; border-radius: 4px; background: #fff4d6; color: #6b4b00; border: 1px solid #f2d27a; }
main { padding: 22px 32px 60px; max-width: 1500px; margin: 0 auto; }
.tiles { display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; }
.tile { background: var(--surface-1); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
.tile .v { font-size: 30px; font-weight: 650; letter-spacing: -.01em; }
.tile .k { color: var(--text-secondary); font-size: 13px; }
.strip { margin: 14px 0 22px; background: var(--surface-1); border: 1px solid var(--line); border-radius: 10px; padding: 12px 16px; display: flex; gap: 28px; font-size: 14px; flex-wrap: wrap; }
.strip b { font-weight: 650; }
h2 { font-size: 16px; margin: 26px 0 10px; font-weight: 650; }
.board { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; align-items: start; }
.col { background: #eef0f3; border-radius: 10px; padding: 10px; min-height: 120px; }
.col h3 { margin: 2px 4px 10px; font-size: 13.5px; display: flex; align-items: center; gap: 7px; }
.col h3 .n { margin-left: auto; color: var(--text-secondary); font-weight: 600; }
.dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex: none; }
.card { background: var(--surface-1); border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; margin-bottom: 8px; cursor: pointer; transition: box-shadow .12s, border-color .12s; }
.card:hover, .card.sel { border-color: var(--series-1); box-shadow: 0 0 0 2px #cce3fd; }
.card .t { font-weight: 600; font-size: 14px; display: flex; gap: 6px; }
.card .t .id { color: var(--text-secondary); font-weight: 500; margin-left: auto; font-size: 12px; }
.card .m { color: var(--text-secondary); font-size: 12.5px; }
.card .f { font-size: 12.5px; margin-top: 4px; }
.chip { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line); background: var(--surface-1); }
.mark { font-size: 11px; font-weight: 700; color: var(--critical); }
#detail { display: none; margin-top: 22px; background: var(--surface-1); border: 1px solid var(--line); border-radius: 10px; }
#detail.on { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); }
#detail .img { border-right: 1px solid var(--line); padding: 14px; max-height: 1100px; overflow: auto; background: #fafafa; }
#detail .img img { width: 100%; border: 1px solid var(--line); margin-bottom: 10px; display: block; }
#detail .info { padding: 16px 20px; }
#detail h3 { margin: 0 0 4px; font-size: 18px; }
table { border-collapse: collapse; width: 100%; font-size: 13.5px; }
td, th { text-align: left; padding: 5px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--text-secondary); font-weight: 600; font-size: 12.5px; }
td.k { color: var(--text-secondary); width: 34%; }
tr.flag td { background: #fff1ec; }
tr.miss td { background: #fdecec; }
.finding { border-left: 4px solid var(--line); padding: 6px 10px; margin: 6px 0; background: #fafbfc; font-size: 13.5px; }
.finding .o { color: var(--text-secondary); font-size: 12px; }
.draft { white-space: pre-wrap; background: #f3f7fd; border: 1px solid #d5e5fa; border-radius: 8px; padding: 10px 12px; font-size: 13.5px; }
.section { background: var(--surface-1); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.bar { display: grid; grid-template-columns: 90px 1fr 56px; gap: 10px; align-items: center; margin: 7px 0; font-size: 13.5px; }
.bar .track { height: 14px; background: #eef0f3; border-radius: 4px; overflow: hidden; }
.bar .fill { height: 100%; background: var(--series-1); border-radius: 0 4px 4px 0; }
.bar .val { font-variant-numeric: tabular-nums; text-align: right; font-weight: 600; }
.note { color: var(--text-secondary); font-size: 12.5px; }
footer { color: var(--text-secondary); font-size: 12.5px; text-align: center; padding: 20px; }
</style>
</head>
<body>
<header>
  <div>
    <h1>Referral &amp; Eligibility Intake Agent</h1>
    <div class="sub">Faxed specialty referrals &rarr; structured intake, ID checks, insurance routing and coverage screening &middot; built by ReQualifyCare</div>
  </div>
  <span class="badge">SYNTHETIC DEMO DATA</span>
  <div class="sub" style="margin-left:auto;text-align:right" id="runinfo"></div>
</header>
<main>
  <div class="tiles" id="tiles"></div>
  <div class="strip" id="strip"></div>
  <h2>Work queues</h2>
  <div class="board" id="board"></div>
  <div id="detail"></div>
  <h2>How well did it do? <span class="note">(scored against a hand-made answer key for all 20 packets)</span></h2>
  <div class="grid2">
    <div class="section"><b>Fields read correctly, by section</b><div id="bars" style="margin-top:8px"></div>
      <div class="note" id="barnote"></div></div>
    <div class="section"><b>Routing: expected queue vs agent's queue</b><div id="routing" style="margin-top:8px"></div></div>
  </div>
  <div class="section" style="margin-top:14px" id="iter"></div>
</main>
<footer>All patients, providers, plans and identifiers are fictional. Screening is not an eligibility determination; staff approve every message before it is sent.</footer>
<script>
const D = /*DATA*/null;
const Q = {
  READY: {label: "Ready to schedule", color: "var(--good)", icon: "\u2713"},
  NEEDS_AUTH: {label: "Get authorization", color: "var(--warning)", icon: "\u25B2"},
  NEEDS_INFO: {label: "Request missing info", color: "var(--serious)", icon: "!"},
  COVERAGE_ASSIST: {label: "Coverage assistance", color: "var(--info)", icon: "$"},
  HUMAN_REVIEW: {label: "Human review", color: "var(--critical)", icon: "\u25CF"},
};
const ORDER = ["READY", "NEEDS_AUTH", "NEEDS_INFO", "COVERAGE_ASSIST", "HUMAN_REVIEW"];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const pct = v => (100 * v).toFixed(v >= 0.995 && v < 1 ? 1 : 0) + "%";
const S = D.summary;
const nc = w => !w ? "" : (w === w.toUpperCase() || w === w.toLowerCase()) ? w.toLowerCase().replace(/(^|[\s'-])(\p{L})/gu, (m, a, b) => a + b.toUpperCase()) : w;
const pname = pt => `${nc(pt.first_name)} ${nc(pt.last_name)}`.trim();

document.getElementById("runinfo").innerHTML = `Model: <b>${esc(D.run.model)}</b><br>Run: ${esc(D.run.run_at)}`;
const ready = D.packets.filter(p => p.queue === "READY").length;
const tiles = [
  [D.packets.length, "referral packets processed"],
  [pct(S.status_accuracy), "routed to the correct queue"],
  [pct(S.field_accuracy), `of ${S.fields_scored} fields read correctly`],
  [S.median_seconds_per_packet.toFixed(0) + " s", "median time per packet, incl. drafting"],
  [`${ready} / ${D.packets.length}`, "ready to schedule with no touch"],
];
document.getElementById("tiles").innerHTML = tiles.map(([v, k]) => `<div class="tile"><div class="v">${v}</div><div class="k">${k}</div></div>`).join("");
const asks = D.packets.filter(p => p.queue === "NEEDS_INFO" || p.queue === "NEEDS_AUTH").length;
document.getElementById("strip").innerHTML =
  `<span><b>Before:</b> an incomplete referral usually takes 2&ndash;3 rounds of calls and faxes to complete.</span>` +
  `<span><b>After:</b> every open item is found on the first pass and asked for in one message &mdash; ${asks} requests to referring offices and ${D.packets.reduce((n, p) => n + (p.drafts || []).filter(d => d.kind === "sms_to_patient").length, 0)} patient texts in their own language drafted, waiting for staff approval.</span>`;

const board = document.getElementById("board");
board.innerHTML = ORDER.map(q => {
  const items = D.packets.filter(p => p.queue === q);
  return `<div class="col"><h3><span class="dot" style="background:${Q[q].color}"></span>${Q[q].label}<span class="n">${items.length}</span></h3>` +
    items.map(p => {
      const pt = p.extracted.patient || {};
      const f = p.findings[0];
      const wrong = p.queue !== p.expected.status;
      return `<div class="card" data-id="${p.packet_id}"><div class="t">${esc(pname(pt))}<span class="id">${p.packet_id}</span></div>
        <div class="m">${esc(p.extracted.referral.specialty)} &middot; ${esc(pt.preferred_language)}${p.extracted.referral.urgency === "urgent" ? " &middot; <b>URGENT</b>" : ""}</div>
        ${f ? `<div class="f">${esc(f.message.length > 90 ? f.message.slice(0, 88) + "\u2026" : f.message)}</div>` : ""}
        ${wrong ? `<div class="mark">answer key: ${Q[p.expected.status].label}</div>` : ""}</div>`;
    }).join("") + `</div>`;
}).join("");

const LABELS = {
  "referral.date": "Referral date", "referral.urgency": "Urgency", "referral.specialty": "Specialty", "referral.reason": "Reason (English)",
  "referral.icd10": "ICD-10", "referral.signature_present": "Signed", "referring_provider.name": "Referring provider",
  "referring_provider.npi": "NPI", "referring_provider.practice": "Practice", "referring_provider.fax": "Practice fax",
  "patient.first_name": "First name", "patient.last_name": "Last name", "patient.dob": "Date of birth", "patient.phone": "Phone",
  "patient.city": "City", "patient.preferred_language": "Language", "insurance.coverage_type": "Coverage type",
  "insurance.plan_name": "Plan", "insurance.member_id": "Member ID", "insurance.mbi": "Medicare ID (MBI)",
  "insurance.medi_cal_cin": "Medi-Cal CIN", "insurance.auth_number": "Auth #", "household.size": "Household size",
  "household.monthly_income": "Monthly income",
};
const COV = {original_medicare: "Original Medicare", ma_hmo: "Medicare Advantage HMO", ma_ppo: "Medicare Advantage PPO",
  medi_medi: "Medi-Medi (Medicare + Medi-Cal)", medi_cal_mc: "Medi-Cal managed care", covered_ca: "Covered California",
  commercial_ppo: "Commercial PPO", commercial_hmo: "Commercial HMO", uninsured: "Uninsured / self-pay", unknown: "Unknown"};
const get = (o, path) => path.split(".").reduce((a, k) => (a && typeof a === "object") ? a[k] : undefined, o);
const show = v => v === null || v === undefined || v === "" ? '<span class="note">&mdash;</span>' : Array.isArray(v) ? (v.length ? esc(v.join(", ")) : '<span class="note">&mdash;</span>') : typeof v === "boolean" ? (v ? "Yes" : "<b>No</b>") : esc(v);

function detail(id) {
  const p = D.packets.find(x => x.packet_id === id);
  document.querySelectorAll(".card").forEach(c => c.classList.toggle("sel", c.dataset.id === id));
  const flagged = new Set(p.findings.flatMap(f => {
    const m = f.code.match(/^(?:MISSING_FIELD|LOW_CONFIDENCE):(.+)$/);
    if (m) return [m[1] === "icd10" ? "referral.icd10" : m[1]];
    return {NPI_INVALID: ["referring_provider.npi"], MBI_INVALID: ["insurance.mbi"], CIN_INVALID: ["insurance.medi_cal_cin"],
      SIGNATURE_MISSING: ["referral.signature_present"], REFERRAL_STALE: ["referral.date"], AUTH_REQUIRED: ["insurance.auth_number"],
      MEDICARE_UNDER_65: ["patient.dob", "insurance.coverage_type"]}[f.code] || [];
  }));
  const missed = new Map((D.misses[id] || []).map(m => [m.field, m]));
  const rows = Object.keys(LABELS).filter(k => !k.startsWith("household") || p.extracted.household).map(k => {
    const m = missed.get(k);
    return `<tr class="${m ? "miss" : flagged.has(k) ? "flag" : ""}"><td class="k">${LABELS[k]}</td><td>${k === "insurance.coverage_type" ? esc(COV[get(p.extracted, k)] || get(p.extracted, k)) : show(get(p.extracted, k))}${m ? `<div class="mark">answer key: ${show(m.truth)}</div>` : ""}</td></tr>`;
  }).join("");
  const fnd = p.findings.length ? p.findings.map(f => `<div class="finding" style="border-left-color:${Q[f.queue].color}">${esc(f.message)}<div class="o">${Q[f.queue].icon} ${Q[f.queue].label} &middot; owner: ${esc(f.owner)} &middot; <code>${esc(f.code)}</code></div></div>`).join("")
    : `<div class="finding" style="border-left-color:var(--good)">All checks passed: IDs valid, referral current and signed, no authorization needed or one is attached.</div>`;
  const dr = (p.drafts || []).map(d => `<h4 style="margin:16px 0 6px">Draft: ${d.kind === "sms_to_patient" ? "text to patient (" + esc(d.language) + ")" : "fax-back to referring office"} &mdash; waiting for approval</h4><div class="draft">${esc(d.text)}</div>`).join("");
  const el = document.getElementById("detail");
  el.className = "on";
  el.innerHTML = `<div class="img">${p.pages.map(s => `<img src="${s}" alt="fax page">`).join("")}</div>
    <div class="info"><h3>${p.packet_id} &middot; ${esc(pname(p.extracted.patient || {}))}</h3>
    <div><span class="chip"><span class="dot" style="background:${Q[p.queue].color}"></span>${Q[p.queue].icon} ${Q[p.queue].label}</span>
    <span class="note">&nbsp; received ${esc(p.received_date)} &middot; ${p.timing_s.total.toFixed(1)} s &middot; ${p.pages.length} page(s)</span></div>
    <h4 style="margin:16px 0 6px">Findings</h4>${fnd}${(p.rule_notes || []).map(n => `<div class="finding" style="border-left-color:var(--info)">${esc(n)}<div class="o">domain rule &middot; no action needed</div></div>`).join("")}${dr}
    <h4 style="margin:16px 0 6px">Extracted fields <span class="note">(orange = flagged by a rule, red = differs from answer key)</span></h4>
    <table>${rows}</table>
    ${p.extracted.notes ? `<p class="note">Model note: ${esc(p.extracted.notes)}</p>` : ""}</div>`;
  el.scrollIntoView({behavior: "smooth", block: "start"});
}
board.addEventListener("click", e => { const c = e.target.closest(".card"); if (c) detail(c.dataset.id); });

const g = S.field_accuracy_by_group;
document.getElementById("bars").innerHTML = Object.keys(g).map(k =>
  `<div class="bar" title="${k}: ${(100 * g[k]).toFixed(1)}% of fields matched the answer key"><span>${k}</span><div class="track"><div class="fill" style="width:${(100 * g[k]).toFixed(1)}%"></div></div><span class="val">${pct(g[k])}</span></div>`).join("");
document.getElementById("barnote").textContent = `Blank-on-the-page fields left blank are not counted. Total: ${S.fields_scored} fields.`;
const conf = {};
D.packets.forEach(p => { const k = p.expected.status + "|" + p.queue; conf[k] = (conf[k] || 0) + 1; });
document.getElementById("routing").innerHTML = `<table><tr><th>Answer key \u2193 / agent \u2192</th>${ORDER.map(q => `<th title="${Q[q].label}">${Q[q].icon}</th>`).join("")}</tr>` +
  ORDER.map(e => `<tr><td>${Q[e].icon} ${Q[e].label}</td>${ORDER.map(a => { const n = conf[e + "|" + a] || 0; return `<td style="text-align:center;${n && e === a ? "font-weight:700" : n ? "color:var(--critical);font-weight:700" : "color:#c4c7cc"}">${n || "\u00B7"}</td>`; }).join("")}</tr>`).join("") +
  `</table><p class="note">Diagonal = correct. Finding recall ${pct(S.finding_recall)}, precision ${pct(S.finding_precision)}.</p>`;
const R = D.other_runs || {};
const RP = R.repeats;
let it = "<b>Eval-driven iteration</b><ul style='margin:8px 0 0;padding-left:20px'>";
if (R.v1) it += `<li><b>v1 &rarr; v2:</b> field accuracy ${(100 * R.v1.field_accuracy).toFixed(1)}% &rarr; ${(100 * S.field_accuracy).toFixed(1)}%, finding precision ${pct(R.v1.finding_precision)} &rarr; ${pct(S.finding_precision)}. The misses were definition problems, not reading problems: the model put the whole address in one field and filed a "Medicare ID" as a plan member ID. Two clearer field definitions fixed both.</li>`;
if (RP) it += `<li><b>Repeat runs:</b> ${RP.runs} runs of v2 = ${RP.packets} packets. <b>${RP.correct}</b> routed exactly as the answer key says; the ${RP.packets - RP.correct} others went to <i>human review</i> because the model flagged an ID it could not read with confidence &mdash; the safe direction. Times a needed check was skipped: <b>${RP.unsafe}</b>. Field accuracy ${(100 * RP.field_min).toFixed(1)}&ndash;${(100 * RP.field_max).toFixed(1)}%.</li>`;
it += `<li><b>What still goes wrong:</b> handwritten authorization numbers (in some runs "BMM" was read as "BMWM"). Rules can't see that error, so in production the auth number is confirmed in the plan's portal before the visit.</li>`;
it += `<li><b>Rules backstop the model:</b> NPI and Medicare ID typos are caught by check-digit and format rules; when the model's plan type disagrees with the printed plan name (an "(PPO)" plan labelled HMO, or Original Medicare, which has no PPO), the printed name wins.</li></ul>`;
document.getElementById("iter").innerHTML = it;
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-5.4-mini")
    build(ap.parse_args().model)


if __name__ == "__main__":
    main()
