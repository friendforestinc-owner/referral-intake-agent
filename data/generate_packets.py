"""Render the synthetic referral packets as fax-quality, image-only PDFs, plus ground-truth JSON.

    python data/generate_packets.py

Writes data/packets/Pxx.pdf (what the agent sees) and data/truth/Pxx.json (the answer key).
"""
import json
import math
import random
import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from data.packets_spec import RECEIVER, build_truth  # noqa: E402

W, H = 1700, 2200  # US Letter at 200 dpi
FONTS = "C:/Windows/Fonts/"


def font(name, size, index=0):
    return ImageFont.truetype(FONTS + name, size, index=index)


F = {
    "h1": font("arialbd.ttf", 46), "h2": font("arialbd.ttf", 30), "lab": font("arialbd.ttf", 24),
    "txt": font("arial.ttf", 27), "small": font("arial.ttf", 21), "mono": font("cour.ttf", 22),
    "hand": font("Inkfree.ttf", 40), "sig": font("segoesc.ttf", 42),
    "zh": font("msyh.ttc", 27), "zhb": font("msyhbd.ttc", 30), "zhh1": font("msyhbd.ttc", 44),
}

LABELS = {
    "form_en": {
        "title": "SPECIALTY REFERRAL REQUEST", "to": "To", "date": "Referral date", "urg": "Urgency",
        "spec": "Specialty requested", "pt": "PATIENT INFORMATION", "name": "Patient name", "dob": "Date of birth",
        "sex": "Sex", "phone": "Phone", "addr": "Address", "lang": "Preferred language", "ins": "INSURANCE",
        "plan": "Plan", "mem": "Member ID", "mbi": "Medicare ID (MBI)", "cin": "Medi-Cal CIN", "auth": "Auth / referral #",
        "clin": "CLINICAL", "reason": "Reason for referral", "dx": "Diagnosis (ICD-10)", "ref": "REFERRING PROVIDER",
        "prov": "Provider", "npi": "NPI", "prac": "Practice", "fax": "Fax", "sign": "Signature", "fin": "FINANCIAL SCREENING (self-pay)",
        "hh": "Household size", "inc": "Monthly household income", "font": "txt", "bold": "lab", "h1": "h1", "h2": "h2",
    },
    "form_zh": {
        "title": "专科转诊单 SPECIALTY REFERRAL", "to": "转至", "date": "转诊日期", "urg": "紧急程度",
        "spec": "转诊科室", "pt": "病人资料", "name": "姓名", "dob": "出生日期", "sex": "性别", "phone": "电话",
        "addr": "地址", "lang": "首选语言", "ins": "保险", "plan": "保险计划", "mem": "会员号", "mbi": "Medicare 号 (MBI)",
        "cin": "Medi-Cal CIN", "auth": "授权 / 转诊号", "clin": "临床资料", "reason": "转诊原因", "dx": "诊断 (ICD-10)",
        "ref": "转诊医生", "prov": "医生", "npi": "NPI", "prac": "诊所", "fax": "传真", "sign": "签名",
        "fin": "经济状况（自费）", "hh": "家庭人数", "inc": "家庭月收入", "font": "zh", "bold": "zhb", "h1": "zhh1", "h2": "zhb",
    },
    "form_es": {
        "title": "SOLICITUD DE REFERENCIA A ESPECIALISTA", "to": "Para", "date": "Fecha de referencia", "urg": "Urgencia",
        "spec": "Especialidad", "pt": "DATOS DEL PACIENTE", "name": "Nombre", "dob": "Fecha de nacimiento", "sex": "Sexo",
        "phone": "Teléfono", "addr": "Dirección", "lang": "Idioma preferido", "ins": "SEGURO MÉDICO", "plan": "Plan",
        "mem": "No. de miembro", "mbi": "Medicare (MBI)", "cin": "Medi-Cal CIN", "auth": "No. de autorización",
        "clin": "INFORMACIÓN CLÍNICA", "reason": "Motivo de la referencia", "dx": "Diagnóstico (ICD-10)",
        "ref": "MÉDICO QUE REFIERE", "prov": "Médico", "npi": "NPI", "prac": "Clínica", "fax": "Fax", "sign": "Firma",
        "fin": "EVALUACIÓN FINANCIERA (sin seguro)", "hh": "Personas en el hogar", "inc": "Ingreso mensual del hogar",
        "font": "txt", "bold": "lab", "h1": "h1", "h2": "h2",
    },
}
LANG_WORD = {"form_zh": {"English": "英语", "Chinese (Mandarin)": "中文（普通话）", "Chinese (Cantonese)": "中文（粤语）"},
             "form_es": {"Spanish": "Español"}}
SEX_WORD = {"form_zh": {"M": "男", "F": "女"}, "form_es": {"M": "Masculino", "F": "Femenino"}}
URG_WORD = {"form_zh": {"routine": "常规", "urgent": "紧急"}, "form_es": {"routine": "Rutina", "urgent": "Urgente"}}


def us_date(iso):
    y, m, d = iso.split("-")
    return f"{m}/{d}/{y}"


def wrap(draw, text, fnt, width):
    """Wrap on spaces, or per character for CJK text."""
    lines, cur = [], ""
    tokens = list(text) if any("\u4e00" <= ch <= "\u9fff" for ch in text) else text.split(" ")
    sep = "" if len(tokens) == len(text) else " "
    for t in tokens:
        trial = (cur + sep + t) if cur else t
        if draw.textlength(trial, font=fnt) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = t
    if cur:
        lines.append(cur)
    return lines


class Page:
    def __init__(self):
        self.img = Image.new("L", (W, H), 255)
        self.d = ImageDraw.Draw(self.img)
        self.y = 150

    def text(self, xy, s, f, fill=0):
        self.d.text(xy, s, font=F[f], fill=fill)

    def rule(self, y=None, w=3):
        y = self.y if y is None else y
        self.d.line([(110, y), (W - 110, y)], fill=0, width=w)

    def section(self, title, f):
        self.y += 22
        self.d.rectangle([110, self.y, W - 110, self.y + 46], fill=225)
        self.text((124, self.y + 6), title, f)
        self.y += 62

    def field(self, x, label, value, lf, vf, width=600, hand=False):
        self.text((x, self.y), label, lf, fill=60)
        lw = self.d.textlength(label, font=F[lf])
        vx = x + lw + 14
        self.d.line([(vx, self.y + 38), (x + width, self.y + 38)], fill=120, width=2)
        if value:
            self.text((vx + 6, self.y - (10 if hand else 0)), value, "hand" if hand else vf)


def fax_header(p, t, page_no, pages):
    c = t["referring_provider"]
    stamp = f"{us_date(t['received_date'])} 09:{(int(t['packet_id'][1:]) * 7) % 60:02d}"
    p.text((110, 40), f"FROM: {c['practice'][:28].upper()}  {c['fax']}   TO: {RECEIVER['fax']}   {stamp}   P.{page_no}/{pages}", "mono")


def synthetic_mark(p):
    p.text((110, H - 70), "SYNTHETIC DEMO DATA - fictional patient, provider and plan. Not a real medical record.", "small", fill=90)


def render_form(t, kind):
    L = LABELS[kind]
    lf, vf = L["bold"], L["font"]
    p = Page()
    pt, ins, ref, rp = t["patient"], t["insurance"], t["referral"], t["referring_provider"]
    p.text((110, p.y), L["title"], L["h1"])
    p.y += 80
    p.text((110, p.y), rp["practice"], "h2")
    p.text((W - 640, p.y + 4), f"Tel {rp['phone']}   Fax {rp['fax']}", "small")
    p.y += 52
    p.rule()
    p.y += 26
    p.field(110, L["to"] + ":", RECEIVER["name"], lf, "txt", width=1000)
    p.y += 64
    urg = URG_WORD.get(kind, {}).get(ref["urgency"], ref["urgency"].capitalize())
    p.field(110, L["date"] + ":", us_date(ref["date"]), lf, "txt", width=640)
    p.field(800, L["urg"] + ":", urg, lf, vf, width=1590)
    p.y += 64
    p.field(110, L["spec"] + ":", ref["specialty"], lf, "txt", width=1000)
    p.y += 50

    p.section(L["pt"], L["h2"])
    p.field(110, L["name"] + ":", f"{pt['last_name'].upper()}, {pt['first_name']}", lf, "txt", width=1000)
    p.field(1040, L["sex"] + ":", SEX_WORD.get(kind, {}).get(pt["sex"], pt["sex"]), lf, vf, width=1590)
    p.y += 64
    p.field(110, L["dob"] + ":", us_date(pt["dob"]) if pt["dob"] else "", lf, "txt", width=740)
    p.field(860, L["phone"] + ":", pt["phone"], lf, "txt", width=1590)
    p.y += 64
    p.field(110, L["addr"] + ":", f"{pt['address']}, {pt['city']}, CA {pt['zip']}", lf, "txt", width=1590)
    p.y += 64
    p.field(110, L["lang"] + ":", LANG_WORD.get(kind, {}).get(pt["preferred_language"], pt["preferred_language"]), lf, vf, width=1000)
    p.y += 50

    p.section(L["ins"], L["h2"])
    p.field(110, L["plan"] + ":", ins["plan_name"], lf, "txt", width=1590)
    p.y += 64
    p.field(110, L["mem"] + ":", ins["member_id"] or "", lf, "txt", width=800)
    p.field(830, L["mbi"] + ":", ins["mbi"] or "", lf, "txt", width=1590)
    p.y += 64
    p.field(110, L["cin"] + ":", ins["medi_cal_cin"] or "", lf, "txt", width=800)
    p.field(830, L["auth"] + ":", ins["auth_number"] or "", lf, "txt", width=1590, hand=bool(ins["auth_number"]))
    p.y += 50

    if t["household"]:
        p.section(L["fin"], L["h2"])
        p.field(110, L["hh"] + ":", str(t["household"]["size"]), lf, "txt", width=700, hand=True)
        p.field(760, L["inc"] + ":", f"${t['household']['monthly_income']:,}", lf, "txt", width=1590, hand=True)
        p.y += 50

    p.section(L["clin"], L["h2"])
    p.text((110, p.y), L["reason"] + ":", lf, fill=60)
    p.y += 44
    reason = t["_render"].get("reason_zh") if kind == "form_zh" else t["_render"].get("reason_es") if kind == "form_es" else None
    for line in wrap(p.d, reason or ref["reason"], F[vf], W - 300):
        p.text((140, p.y), line, vf)
        p.y += 40
    p.y += 16
    p.field(110, L["dx"] + ":", "   ".join(ref["icd10"]), lf, "txt", width=1590, hand=True)
    p.y += 50

    p.section(L["ref"], L["h2"])
    p.field(110, L["prov"] + ":", rp["name"], lf, "txt", width=900)
    p.field(930, L["npi"] + ":", rp["npi"], lf, "txt", width=1590)
    p.y += 64
    p.field(110, L["prac"] + ":", rp["practice"], lf, "txt", width=1590)
    p.y += 78
    p.text((110, p.y), L["sign"] + ":", lf, fill=60)
    p.d.line([(260, p.y + 40), (1000, p.y + 40)], fill=120, width=2)
    if ref["signature_present"]:
        p.text((290, p.y - 22), rp["name"].replace("Dr. ", "").split(",")[0], "sig")
    p.text((1060, p.y), L["date"] + ": " + us_date(ref["date"]), "txt")
    return p


def render_letter(t):
    p = Page()
    rp, pt, ins, ref = t["referring_provider"], t["patient"], t["insurance"], t["referral"]
    p.text((110, p.y), rp["practice"], "h1")
    p.y += 64
    p.text((110, p.y), f"{rp['name']}   |   NPI {rp['npi']}   |   Tel {rp['phone']}   |   Fax {rp['fax']}", "small")
    p.y += 40
    p.rule()
    p.y += 50
    d = date.fromisoformat(ref["date"])
    p.text((110, p.y), d.strftime("%B %d, %Y").replace(" 0", " "), "txt")
    p.y += 70
    for line in [RECEIVER["name"], f"Attn: {ref['specialty']} intake", f"Fax {RECEIVER['fax']}"]:
        p.text((110, p.y), line, "txt")
        p.y += 40
    p.y += 40
    p.text((110, p.y), f"RE: {pt['first_name']} {pt['last_name']}   DOB {us_date(pt['dob'])}", "lab")
    p.y += 70
    ids = []
    if ins["mbi"]:
        ids.append(f"Medicare ID {ins['mbi']}")
    if ins["member_id"]:
        ids.append(f"member ID {ins['member_id']}")
    body = (
        f"Dear Colleague, I am referring my patient, {pt['first_name']} {pt['last_name']}, a "
        f"{d.year - int(pt['dob'][:4])}-year-old {'man' if pt['sex'] == 'M' else 'woman'}, for {ref['specialty'].lower()} "
        f"evaluation: {ref['reason']}. Pertinent diagnoses: {', '.join(ref['icd10'])}. "
        f"Coverage is {ins['plan_name']}" + (f" ({', '.join(ids)})" if ids else "") + ". "
        + (f"Authorization number {ins['auth_number']}. " if ins["auth_number"] else "")
        + f"The patient lives at {pt['address']}, {pt['city']}, CA {pt['zip']} and can be reached at {pt['phone']}; "
        f"preferred language is {pt['preferred_language']}. Please contact my office with any questions. "
        f"Thank you for seeing this patient."
    )
    for line in wrap(p.d, body, F["txt"], W - 240):
        p.text((110, p.y), line, "txt")
        p.y += 44
    p.y += 50
    p.text((110, p.y), "Sincerely,", "txt")
    p.y += 50
    if ref["signature_present"]:
        p.text((120, p.y), rp["name"].replace("Dr. ", "").split(",")[0], "sig")
    p.y += 80
    p.text((110, p.y), rp["name"], "txt")
    return p


def render_card(t):
    p = Page()
    ins, pt = t["insurance"], t["patient"]
    p.text((110, p.y), "COPY OF INSURANCE CARD(S)", "h2")
    p.y += 80
    x0, y0, x1, y1 = 200, p.y, 1300, p.y + 620
    p.d.rounded_rectangle([x0, y0, x1, y1], radius=36, outline=0, width=5)
    title = "MEDICARE HEALTH INSURANCE (sample card)" if ins["coverage_type"] == "original_medicare" else ins["plan_name"]
    p.text((x0 + 50, y0 + 40), title[:44], "h2")
    p.text((x0 + 50, y0 + 130), "Name / Nombre", "small", fill=70)
    p.text((x0 + 50, y0 + 160), f"{pt['first_name'].upper()} {pt['last_name'].upper()}", "h2")
    row = y0 + 250
    if ins["mbi"]:
        p.text((x0 + 50, row), "Medicare Number", "small", fill=70)
        p.text((x0 + 50, row + 30), ins["mbi"], "h2")
        row += 110
    if ins["member_id"]:
        p.text((x0 + 50, row), "Member ID", "small", fill=70)
        p.text((x0 + 50, row + 30), ins["member_id"], "h2")
        row += 110
    if ins["medi_cal_cin"]:
        p.text((x0 + 50, row), "Medi-Cal CIN", "small", fill=70)
        p.text((x0 + 50, row + 30), ins["medi_cal_cin"], "h2")
    return p


def degrade(img, rng, quality):
    """Make a clean page look like it went through a fax machine."""
    angle = rng.uniform(-1.2, 1.2) if quality == "normal" else rng.choice([-2.6, 2.4])
    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.6 if quality == "normal" else 1.1))
    noise_amt = 0.004 if quality == "normal" else 0.012
    px = img.load()
    for _ in range(int(W * H * noise_amt)):
        x, y = rng.randrange(W), rng.randrange(H)
        px[x, y] = 0 if rng.random() < 0.5 else 255
    # fax machines are 1-bit; threshold with a little dither-ish bias
    img = img.point(lambda v: 0 if v < (150 if quality == "normal" else 165) else 255, mode="L")
    if quality == "poor":  # streak lines
        d = ImageDraw.Draw(img)
        for _ in range(3):
            y = rng.randrange(200, H - 200)
            d.line([(0, y), (W, y + rng.randint(-3, 3))], fill=0, width=2)
    return img


def main():
    truth = build_truth()
    (ROOT / "data/packets").mkdir(parents=True, exist_ok=True)
    (ROOT / "data/truth").mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    for pid, t in truth.items():
        r = t["_render"]
        pages = [render_letter(t) if r["template"] == "letter_en" else render_form(t, r["template"])]
        if r["card"]:
            pages.append(render_card(t))
        imgs = []
        for i, p in enumerate(pages, 1):
            fax_header(p, t, i, len(pages))
            synthetic_mark(p)
            imgs.append(degrade(p.img, rng, r["quality"]).convert("1"))
        imgs[0].save(ROOT / f"data/packets/{pid}.pdf", save_all=True, append_images=imgs[1:], resolution=200)
        clean = {k: v for k, v in t.items() if k != "_render"}
        (ROOT / f"data/truth/{pid}.json").write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
        print(pid, r["template"], len(pages), "page(s)")


if __name__ == "__main__":
    main()
