"""Step 2: deterministic checks and routing. No model calls here: every rule is auditable code.

Each finding is a reason code plus a plain-English explanation and who has to act.
The packet's queue is decided by the most serious finding.
"""
import json
import math
from datetime import date
from pathlib import Path

from agent.ids import cin_valid, icd10_valid, mbi_valid, npi_valid

CFG = json.loads((Path(__file__).resolve().parents[1] / "config/rules_2026.json").read_text(encoding="utf-8"))

# queue precedence, most serious first
QUEUES = ["HUMAN_REVIEW", "NEEDS_INFO", "NEEDS_AUTH", "COVERAGE_ASSIST", "READY"]
QUEUE_LABEL = {
    "HUMAN_REVIEW": "Human review",
    "NEEDS_INFO": "Request missing info",
    "NEEDS_AUTH": "Get authorization",
    "COVERAGE_ASSIST": "Coverage assistance",
    "READY": "Ready to schedule",
}
CRITICAL_FIELDS = {"referring_provider.npi", "insurance.mbi", "insurance.medi_cal_cin", "insurance.member_id",
                   "patient.dob", "referral.icd10", "insurance.auth_number", "patient.last_name"}


def _get(d, path):
    for k in path.split("."):
        d = (d or {}).get(k)
    return d


def _queue_for(code):
    if code.startswith(("LOW_CONFIDENCE", "MEDICARE_UNDER_65")):
        return "HUMAN_REVIEW"
    if code.startswith(("MISSING_FIELD", "NPI_INVALID", "MBI_INVALID", "CIN_INVALID", "ICD10_INVALID",
                        "SIGNATURE_MISSING", "REFERRAL_STALE")):
        return "NEEDS_INFO"
    if code == "AUTH_REQUIRED":
        return "NEEDS_AUTH"
    if code.startswith("COVERAGE_SCREEN"):
        return "COVERAGE_ASSIST"
    return "HUMAN_REVIEW"


def fpl_pct(size, monthly_income):
    g = CFG["hhs_poverty_guidelines_2026"]
    base = g["by_size"].get(str(size)) or g["by_size"]["8"] + (size - 8) * g["each_additional"]
    return 100 * monthly_income * 12 / base


def medi_cal_limit(size):
    t = CFG["medi_cal_magi_adult_138_monthly_2026"]["by_size"]
    if str(size) in t:
        return t[str(size)]
    # beyond 8: same DHCS method on the extended guideline
    g = CFG["hhs_poverty_guidelines_2026"]
    annual = g["by_size"]["8"] + (size - 8) * g["each_additional"]
    return math.ceil(annual * 1.33 / 12) + math.ceil(annual * 0.05 / 12)


def resolve_coverage(x):
    """Domain rules: the printed plan name outranks the model's classification when they disagree.
    - Original Medicare has no HMO/PPO/SNP products, so a plan named that way is Medicare Advantage.
    - A Medicare plan whose name says (PPO) is not an HMO, and vice versa.
    Returns (coverage_type, note or None)."""
    import re
    cov = _get(x, "insurance.coverage_type") or "unknown"
    name = _get(x, "insurance.plan_name") or ""
    plan = name.upper()
    says = {k for k in ("HMO", "PPO", "SNP", "ADVANTAGE") if re.search(rf"\b{k}\b", plan)}
    new = cov
    if cov == "original_medicare" and says:
        new = "medi_medi" if ("SNP" in says and ("MEDI-CAL" in plan or "MEDI-MEDI" in plan)) else (
            "ma_hmo" if "HMO" in says else "ma_ppo")
    elif cov == "ma_hmo" and "PPO" in says and "HMO" not in says:
        new = "ma_ppo"
    elif cov == "ma_ppo" and "HMO" in says and "PPO" not in says:
        new = "ma_hmo"
    if new != cov:
        return new, f"Coverage type corrected from {cov} to {new}: the printed plan name '{name}' says otherwise."
    return cov, None


def check(x, received_date):
    """x = extracted packet (agent/extract.py schema). Returns list of findings."""
    f = []

    def add(code, msg, owner, ask=None):
        """ask = the sentence we send to the referring office, if this is theirs to fix."""
        f.append({"code": code, "message": msg, "owner": owner, "queue": _queue_for(code), "ask": ask})

    cov, _ = resolve_coverage(x)
    required = {
        "referral.date": "referral date", "referral.specialty": "specialty", "referral.reason": "reason for referral",
        "referring_provider.name": "referring provider name", "referring_provider.npi": "referring provider NPI",
        "patient.first_name": "patient first name", "patient.last_name": "patient last name",
        "patient.dob": "patient date of birth", "patient.phone": "patient phone",
    }
    if cov in CFG["medicare_coverage"]:
        required["insurance.mbi"] = "Medicare ID (MBI)"
    if cov in CFG["member_id_coverage"]:
        required["insurance.member_id"] = "plan member ID"
    if cov in CFG["cin_coverage"]:
        required["insurance.medi_cal_cin"] = "Medi-Cal CIN"
    for path, label in required.items():
        if not _get(x, path):
            add(f"MISSING_FIELD:{path}", f"Missing {label}.", "referring office", f"Please send the {label}.")
    if not _get(x, "referral.icd10"):
        add("MISSING_FIELD:icd10", "No ICD-10 diagnosis code on the referral.", "referring office",
            "Please send the ICD-10 diagnosis code(s) for this referral.")
    if cov == "unknown":
        add("MISSING_FIELD:insurance.coverage_type", "Coverage type could not be determined.", "referring office",
            "Please send a copy of the patient's insurance card (front and back).")

    npi = _get(x, "referring_provider.npi")
    if npi and not npi_valid(npi.replace(" ", "")):
        add("NPI_INVALID", f"NPI {npi} fails the CMS check-digit test (likely a typo).", "referring office",
            f"Please confirm the referring provider's NPI. The number on the referral ({npi}) does not pass the NPI check digit.")
    mbi = _get(x, "insurance.mbi")
    if mbi and not mbi_valid(mbi):
        add("MBI_INVALID", f"Medicare ID {mbi} is not a valid MBI format (MBIs never use S, L, O, I, B or Z).", "referring office",
            f"Please confirm the patient's Medicare number. {mbi} is not a valid Medicare ID format; a copy of the Medicare card is ideal.")
    cin = _get(x, "insurance.medi_cal_cin")
    if cin and not cin_valid(cin):
        add("CIN_INVALID", f"Medi-Cal CIN {cin} should be 8 digits followed by a letter.", "referring office",
            f"Please confirm the patient's Medi-Cal CIN ({cin} is not a valid format); a copy of the BIC card is ideal.")
    for code in _get(x, "referral.icd10") or []:
        if not icd10_valid(code):
            add(f"ICD10_INVALID:{code}", f"'{code}' is not a valid ICD-10-CM code format.", "referring office",
                f"Please confirm diagnosis code '{code}'; it is not a valid ICD-10-CM code.")

    if _get(x, "referral.signature_present") is False:
        add("SIGNATURE_MISSING", "Referral is not signed by the referring provider.", "referring office",
            "Please re-send the referral signed by the referring provider.")

    rec = date.fromisoformat(received_date)
    rdate = _get(x, "referral.date")
    if rdate:
        try:
            age_days = (rec - date.fromisoformat(rdate)).days
            if age_days > CFG["referral_valid_days"]:
                add("REFERRAL_STALE", f"Referral dated {rdate} is {age_days} days old (limit {CFG['referral_valid_days']}); "
                                      "ask for a current referral.", "referring office",
                    f"Please send a current referral. The one we received is dated {rdate}, more than "
                    f"{CFG['referral_valid_days']} days ago.")
        except ValueError:
            add("MISSING_FIELD:referral.date", f"Unreadable referral date '{rdate}'.", "referring office",
                "Please confirm the date of the referral.")

    dob = _get(x, "patient.dob")
    if dob and cov in CFG["medicare_coverage"]:
        try:
            b = date.fromisoformat(dob)
            age = rec.year - b.year - ((rec.month, rec.day) < (b.month, b.day))
            if age < 65:
                add("MEDICARE_UNDER_65", f"Patient is {age} with Medicare coverage - confirm the basis (disability/ESRD) "
                                         "and active entitlement in the eligibility system.", "intake staff")
        except ValueError:
            pass

    if cov in CFG["auth_required_coverage"] and not _get(x, "insurance.auth_number"):
        plan = _get(x, "insurance.plan_name") or cov
        add("AUTH_REQUIRED", f"{plan} requires a referral/authorization before the specialist visit; none attached. "
                             "Request it from the plan or PCP before scheduling.", "auth coordinator",
            f"{plan} requires a referral/authorization for this specialist visit. Please submit it to the plan and fax "
            "us the authorization number.")

    if cov == "uninsured":
        hh = x.get("household")
        if not hh:
            add("MISSING_FIELD:household", "Self-pay patient with no household size/income for coverage screening.", "intake staff")
        else:
            size, inc = int(hh["size"]), float(hh["monthly_income"])
            pct = fpl_pct(size, inc)
            limit = medi_cal_limit(size)
            if inc <= limit:
                add("COVERAGE_SCREEN_MEDI_CAL",
                    f"Self-pay. Household of {size} at ${inc:,.0f}/month (~{pct:.0f}% FPL) is at or under the Medi-Cal "
                    f"adult limit of ${limit:,}/month. Offer Medi-Cal application help before the visit.", "enrollment specialist")
            else:
                cc = CFG["covered_ca_2027"]
                band = next((b for b in cc["applicable_pct_bands"] if b["from"] <= pct < b["to"]), None)
                if band:
                    msg = (f"Self-pay. ~{pct:.0f}% FPL: likely eligible for a Covered California premium tax credit "
                           f"(2027 expected contribution about {band['pct']}% of income)")
                    msg += "; may also qualify for California's state premium subsidy." if pct <= cc["state_premium_subsidy_max_fpl_pct"] else "."
                else:
                    msg = f"Self-pay. ~{pct:.0f}% FPL: above the 400% cap, so no federal premium tax credit; Covered California at full price."
                add("COVERAGE_SCREEN_COVERED_CA", msg + " Open enrollment for 2027 runs through Jan 31.", "enrollment specialist")

    for path in x.get("low_confidence_fields") or []:
        p = path.replace("referral.icd10", "referral.icd10")
        if p in CRITICAL_FIELDS or p.split("[")[0] in CRITICAL_FIELDS:
            add(f"LOW_CONFIDENCE:{p}", f"The model could not read {p} with confidence; check against the image.", "intake staff")
    return f


def route(findings):
    if not findings:
        return "READY"
    return min((fi["queue"] for fi in findings), key=QUEUES.index)
