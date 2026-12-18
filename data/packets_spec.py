"""The 20 synthetic referral packets: what is printed on each, and what the right outcome is.

Everything here is invented. Names, clinics, plans and IDs are fictional; NPIs and MBIs are
random values that pass the format/check-digit rules. Any match to a real person, provider or
plan is coincidental.

The demo receiving practice is "Diablo Valley Specialty Group" (fictional), a multi-specialty
group (cardiology, urology, podiatry, ENT) that receives referrals by fax.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.ids import make_mbi, make_npi  # noqa: E402

RECEIVER = {"name": "Diablo Valley Specialty Group", "fax": "925-555-0100"}

CLINICS = {
    "bayview": {"practice": "Bayview Family Medicine", "city": "Oakland", "phone": "510-555-0142", "fax": "510-555-0143"},
    "trivalley": {"practice": "Tri-Valley Primary Care", "city": "Livermore", "phone": "925-555-0171", "fax": "925-555-0172"},
    "fremont": {"practice": "Fremont Community Health Center", "city": "Fremont", "phone": "510-555-0118", "fax": "510-555-0119"},
    "mission": {"practice": "Mission Street Medical Clinic", "city": "San Francisco", "phone": "415-555-0126", "fax": "415-555-0127"},
    "eastbay": {"practice": "East Bay Internal Medicine", "city": "Hayward", "phone": "510-555-0164", "fax": "510-555-0165"},
}

PLANS = {
    "original_medicare": "Original Medicare (Part A & B)",
    "ma_hmo": "Bayside Senior Advantage (HMO)",
    "ma_ppo": "Pacific Gold Medicare (PPO)",
    "medi_medi": "Bayside Medi-Medi Plan (HMO D-SNP)",
    "medi_cal_mc": "Alameda Community Health Plan (Medi-Cal)",
    "covered_ca": "Golden State Health Silver 73 (PPO) - Covered California",
    "commercial_ppo": "Summit Commercial PPO",
    "uninsured": "None / self-pay",
}

# expected status precedence (highest wins): HUMAN_REVIEW > NEEDS_INFO > NEEDS_AUTH > COVERAGE_ASSIST > READY

def _p(**kw):
    base = {
        "template": "form_en", "language": "English", "urgency": "routine", "signed": True,
        "auth_number": None, "household": None, "card": False, "quality": "normal", "pages": 1,
    }
    base.update(kw)
    return base


SPECS = [
    _p(id="P01", clinic="bayview", received="2026-12-07", ref_date="2026-12-04", specialty="Cardiology",
       patient=("Walter", "Kim", "1949-03-11", "M", "Oakland", "94611"), coverage="original_medicare",
       reason="Exertional chest tightness x 3 weeks; abnormal ECG (nonspecific ST changes). Please evaluate for stress testing.",
       icd10=["R07.89", "R94.31"], card=True, expect="READY", expect_reasons=[]),
    _p(id="P02", clinic="trivalley", received="2026-12-07", ref_date="2026-12-03", specialty="Urology",
       patient=("Dolores", "Ramirez", "1951-07-22", "F", "Livermore", "94550"), coverage="ma_ppo",
       reason="Recurrent UTIs (4 in past 12 months) despite prophylaxis. Request urology consult.",
       icd10=["N39.0", "Z87.440"], expect="READY", expect_reasons=[]),
    _p(id="P03", template="letter_en", clinic="eastbay", received="2026-12-08", ref_date="2026-12-05", specialty="Cardiology",
       patient=("Harold", "Bennett", "1946-11-02", "M", "Hayward", "94541"), coverage="ma_hmo",
       reason="new-onset atrial fibrillation found on routine visit, rate controlled on metoprolol; needs cardiology evaluation and anticoagulation plan",
       icd10=["I48.91"], expect="NEEDS_AUTH", expect_reasons=["AUTH_REQUIRED"]),
    _p(id="P04", template="form_zh", language="Chinese (Mandarin)", clinic="fremont", received="2026-12-08", ref_date="2026-12-06",
       specialty="Cardiology", patient=("Mei", "Zhao", "1944-05-18", "F", "Fremont", "94538"), coverage="medi_medi",
       reason="Lower-extremity edema and shortness of breath on exertion; BNP elevated. Evaluate for heart failure.",
       reason_zh="下肢水肿，活动后气短；BNP 升高。请评估是否为心力衰竭。",
       icd10=["R60.0", "R06.09"], card=True, pages=2, expect="NEEDS_AUTH", expect_reasons=["AUTH_REQUIRED"]),
    _p(id="P05", clinic="bayview", received="2026-12-09", ref_date="2026-12-08", specialty="Podiatry",
       patient=("Andre", "Thompson", "1968-09-30", "M", "Oakland", "94607"), coverage="medi_cal_mc", auth_number="ACH-2026-118457",
       reason="Type 2 diabetic with peripheral neuropathy and a non-healing callus on the right plantar forefoot. Diabetic foot care.",
       icd10=["E11.42", "L84"], expect="READY", expect_reasons=[]),
    _p(id="P06", template="form_es", language="Spanish", clinic="fremont", received="2026-12-09", ref_date="2026-12-07", specialty="ENT",
       patient=("Rosa", "Hernandez", "1979-02-14", "F", "Fremont", "94536"), coverage="medi_cal_mc",
       reason="Chronic sinusitis, 4 courses of antibiotics this year, nasal obstruction. ENT evaluation.",
       reason_es="Sinusitis crónica, 4 tratamientos con antibióticos este año, obstrucción nasal. Evaluación por otorrinolaringología.",
       icd10=["J32.9", "J34.89"], expect="NEEDS_AUTH", expect_reasons=["AUTH_REQUIRED"]),
    _p(id="P07", clinic="mission", received="2026-12-10", ref_date="2026-12-09", specialty="Cardiology",
       patient=("Eleanor", "Price", "1950-01-27", "F", "San Francisco", "94110"), coverage="original_medicare",
       reason="Palpitations and a 2/6 systolic murmur, new. Echo and cardiology consult requested.",
       icd10=["R00.2", "R01.1"], npi_typo=True, expect="NEEDS_INFO", expect_reasons=["NPI_INVALID"]),
    _p(id="P08", clinic="trivalley", received="2026-12-10", ref_date="2026-12-09", specialty="Urology",
       patient=("George", "Okafor", "1947-08-08", "M", "Pleasanton", "94566"), coverage="original_medicare",
       reason="Rising PSA (4.1 -> 6.8 ng/mL over 12 months). Urology evaluation, consider biopsy.",
       icd10=["R97.20"], mbi_letter_o=True, card=True, pages=2, expect="NEEDS_INFO", expect_reasons=["MBI_INVALID"]),
    _p(id="P09", template="letter_en", clinic="mission", received="2026-12-11", ref_date="2026-12-10", specialty="Cardiology",
       patient=("Priya", "Natarajan", "1971-04-03", "F", "San Francisco", "94117"), coverage="covered_ca",
       reason="Uncontrolled hypertension on three agents, family history of early CAD. Cardiology input on management.",
       icd10=["I10", "Z82.49"], expect="READY", expect_reasons=[]),
    _p(id="P10", clinic="eastbay", received="2026-12-11", ref_date="2026-12-10", specialty="ENT",
       patient=("Marcus", "Lee", "1985-12-19", "M", "Castro Valley", "94546"), coverage="commercial_ppo",
       reason="Unilateral hearing loss, left ear, 2 months, with tinnitus. Audiology and ENT evaluation.",
       icd10=["H91.92", "H93.12"], signed=False, expect="NEEDS_INFO", expect_reasons=["SIGNATURE_MISSING"]),
    _p(id="P11", template="form_zh", language="Chinese (Cantonese)", clinic="fremont", received="2026-12-14", ref_date="2026-12-11",
       specialty="Podiatry", patient=("Wing", "Chan", None, "M", "Union City", "94587"), coverage="original_medicare",
       reason="Painful ingrown toenail, right great toe, recurrent. Podiatry evaluation.",
       reason_zh="右脚大脚趾甲反复内生，疼痛。请足科评估。",
       icd10=["L60.0"], expect="NEEDS_INFO", expect_reasons=["MISSING_FIELD:patient.dob"]),
    _p(id="P12", clinic="bayview", received="2026-12-14", ref_date="2026-12-12", specialty="Cardiology",
       patient=("Luis", "Morales", "1975-06-09", "M", "Oakland", "94601"), coverage="uninsured",
       household={"size": 1, "monthly_income": 1450},
       reason="Syncope episode at work, no prior cardiac history. ECG shows first-degree AV block.",
       icd10=["R55", "I44.0"], expect="COVERAGE_ASSIST", expect_reasons=["COVERAGE_SCREEN_MEDI_CAL"]),
    _p(id="P13", template="form_es", language="Spanish", clinic="fremont", received="2026-12-14", ref_date="2026-12-12", specialty="Urology",
       patient=("Ana", "Gutierrez", "1982-10-21", "F", "Newark", "94560"), coverage="uninsured",
       household={"size": 3, "monthly_income": 4600},
       reason="Kidney stone on CT, 7 mm left ureteral, intermittent flank pain. Urology follow-up.",
       reason_es="Cálculo renal en TC, 7 mm ureteral izquierdo, dolor intermitente en el flanco. Seguimiento con urología.",
       icd10=["N20.1"], expect="COVERAGE_ASSIST", expect_reasons=["COVERAGE_SCREEN_COVERED_CA"]),
    _p(id="P14", clinic="eastbay", received="2026-12-15", ref_date="2026-12-12", specialty="Cardiology",
       patient=("Darnell", "Woods", "1974-03-15", "M", "San Leandro", "94577"), coverage="original_medicare",
       reason="Dilated cardiomyopathy, EF 30%, on GDMT. Establish care with cardiology.",
       icd10=["I42.0"], expect="HUMAN_REVIEW", expect_reasons=["MEDICARE_UNDER_65"]),
    _p(id="P15", template="letter_en", clinic="trivalley", received="2026-12-15", ref_date="2026-08-20", specialty="Urology",
       patient=("Barbara", "Novak", "1952-12-01", "F", "Dublin", "94568"), coverage="original_medicare",
       reason="microscopic hematuria on two urinalyses; former smoker. Requesting cystoscopy evaluation",
       icd10=["R31.29", "Z87.891"], expect="NEEDS_INFO", expect_reasons=["REFERRAL_STALE"]),
    _p(id="P16", clinic="bayview", received="2026-12-15", ref_date="2026-12-14", specialty="Cardiology",
       patient=("Frances", "O'Neill", "1948-02-26", "F", "Alameda", "94501"), coverage="ma_hmo", auth_number="BSA-7731942",
       reason="Aortic stenosis, moderate on last echo (2025); now with exertional dyspnea. Repeat echo and consult.",
       icd10=["I35.0", "R06.09"], card=True, pages=2, expect="READY", expect_reasons=[]),
    _p(id="P17", template="form_zh", language="Chinese (Mandarin)", clinic="fremont", received="2026-12-16", ref_date="2026-12-15",
       specialty="ENT", patient=("Jian", "Liu", "1958-07-07", "M", "Fremont", "94539"), coverage="medi_cal_mc", auth_number="ACH-2026-120933",
       reason="Hoarseness for 6 weeks, former smoker. Laryngoscopy evaluation.",
       reason_zh="声音嘶哑 6 周，曾吸烟。请做喉镜评估。",
       icd10=[], expect="NEEDS_INFO", expect_reasons=["MISSING_FIELD:icd10"]),
    _p(id="P18", clinic="mission", received="2026-12-16", ref_date="2026-12-15", specialty="Podiatry",
       patient=("Kevin", "Duarte", "1990-05-12", "M", "Daly City", "94014"), coverage="commercial_ppo",
       reason="Plantar fasciitis, bilateral, 6 months, failed PT and orthotics.",
       icd10=["M72.2"], expect="READY", expect_reasons=[]),
    _p(id="P19", clinic="trivalley", received="2026-12-16", ref_date="2026-12-16", specialty="Cardiology", urgency="urgent",
       patient=("Ruth", "Feldman", "1943-09-04", "F", "Pleasanton", "94588"), coverage="original_medicare",
       reason="URGENT: new LBBB on ECG with exertional chest pain. Please see within 1 week.",
       icd10=["I44.7", "R07.9"], quality="poor", expect="READY", expect_reasons=[]),
    _p(id="P20", template="form_es", language="Spanish", clinic="eastbay", received="2026-12-16", ref_date="2026-12-15", specialty="Podiatry",
       patient=("Jose", "Castillo", "1950-04-17", "M", "Hayward", "94544"), coverage="medi_medi", auth_number="BMM-5502817",
       reason="Diabetic foot ulcer, left heel, Wagner grade 1. Wound care and podiatry.",
       reason_es="Úlcera de pie diabético, talón izquierdo, Wagner grado 1. Cuidado de herida y podología.",
       icd10=["E11.621", "L97.421"], expect="READY", expect_reasons=[]),
]

DOCTORS = ["Dr. Susan Park, MD", "Dr. Michael Grant, MD", "Dr. Linda Chou, DO", "Dr. Ahmed Rahman, MD",
           "Dr. Teresa Vargas, MD", "Dr. Paul Nguyen, MD", "Dr. Grace Ho, MD", "Dr. Daniel Ortiz, MD"]


def build_truth():
    """Fill in generated IDs and return {packet_id: truth_dict}."""
    rng = random.Random(20261217)
    doctors = {}
    out = {}
    for s in SPECS:
        c = CLINICS[s["clinic"]]
        key = s["clinic"]
        if key not in doctors:
            doctors[key] = (DOCTORS[len(doctors) % len(DOCTORS)], make_npi(rng))
        doc, npi = doctors[key]
        if s.get("npi_typo"):
            # transpose two middle digits: a classic fax/typing error that breaks the check digit
            d = list(npi)
            d[4], d[5] = d[5], d[4]
            if d[4] == d[5]:
                d[6] = str((int(d[6]) + 1) % 10)
            npi = "".join(d)
        first, last, dob, sex, city, zip_ = s["patient"]
        cov = s["coverage"]
        mbi = make_mbi(rng) if cov in ("original_medicare", "ma_hmo", "ma_ppo", "medi_medi") else None
        if mbi and s.get("mbi_letter_o"):
            mbi = mbi[:5] + "O" + mbi[6:]  # position 5 is a letter slot; O is never issued
        cin = None
        if cov in ("medi_cal_mc", "medi_medi"):
            cin = "".join(str(rng.randint(0, 9)) for _ in range(8)) + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
        member_id = None
        if cov in ("ma_hmo", "ma_ppo", "medi_medi", "covered_ca", "commercial_ppo"):
            member_id = rng.choice("BPGS") + "".join(str(rng.randint(0, 9)) for _ in range(9))
        phone = f"{rng.choice(['510', '925', '415'])}-555-{rng.randint(1000, 1999):04d}"
        street = f"{rng.randint(100, 9999)} {rng.choice(['Oak', 'Maple', 'Mission', 'Foothill', 'Center', 'Grand', 'Mowry'])} {rng.choice(['St', 'Ave', 'Blvd', 'Way'])}"
        out[s["id"]] = {
            "packet_id": s["id"],
            "received_date": s["received"],
            "referral": {
                "date": s["ref_date"], "urgency": s["urgency"], "specialty": s["specialty"],
                "reason": s["reason"], "icd10": s["icd10"], "signature_present": s["signed"],
            },
            "referring_provider": {"name": doc, "npi": npi, "practice": c["practice"], "phone": c["phone"], "fax": c["fax"]},
            "patient": {"first_name": first, "last_name": last, "dob": dob, "sex": sex, "phone": phone,
                        "address": street, "city": city, "zip": zip_, "preferred_language": s["language"]},
            "insurance": {"coverage_type": cov, "plan_name": PLANS[cov], "member_id": member_id,
                          "mbi": mbi, "medi_cal_cin": cin, "auth_number": s["auth_number"]},
            "household": s["household"],
            "expected": {"status": s["expect"], "reasons": s["expect_reasons"]},
            "_render": {k: s.get(k) for k in ("template", "card", "quality", "pages", "reason_zh", "reason_es")},
        }
    return out
