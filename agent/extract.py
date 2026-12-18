"""Step 1: read a faxed referral packet with a vision model and return structured fields.

The model only transcribes and classifies. Every judgment that has a right answer in a
rulebook (ID check digits, auth requirements, income thresholds) happens later, in code.
"""
import base64
import io
import json
import time

import pypdfium2 as pdfium
from openai import OpenAI

S = {"type": "string"}
SN = {"type": ["string", "null"]}

COVERAGE_TYPES = ["original_medicare", "ma_hmo", "ma_ppo", "medi_medi", "medi_cal_mc",
                  "covered_ca", "commercial_ppo", "commercial_hmo", "uninsured", "unknown"]


def obj(props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SCHEMA = obj({
    "referral": obj({
        "date": {**SN, "description": "Referral date written on the document, ISO YYYY-MM-DD"},
        "urgency": {"type": "string", "enum": ["routine", "urgent"]},
        "specialty": {**SN, "description": "Cardiology, Urology, Podiatry or ENT"},
        "reason": {**SN, "description": "Reason for referral, translated to English if written in another language"},
        "icd10": {"type": "array", "items": S, "description": "ICD-10 codes exactly as written; [] if none"},
        "signature_present": {"type": "boolean", "description": "true only if a handwritten/cursive provider signature is visible"},
    }),
    "referring_provider": obj({"name": SN, "npi": {**SN, "description": "10 digits exactly as printed"},
                               "practice": SN, "phone": SN, "fax": SN}),
    "patient": obj({"first_name": SN, "last_name": SN, "dob": {**SN, "description": "ISO YYYY-MM-DD, null if blank"},
                    "sex": {"type": ["string", "null"], "enum": ["M", "F", None],
                            "description": "M/F if stated, including in prose ('a 68-year-old man')"},
                    "phone": SN, "address": {**SN, "description": "Street line only, e.g. '123 Oak St'"},
                    "city": {**SN, "description": "City, split out of the address"}, "zip": {**SN, "description": "5-digit ZIP, split out of the address"}, "preferred_language": {**SN, "description": "In English, e.g. 'Spanish', 'Chinese (Cantonese)'"}}),
    "insurance": obj({
        "coverage_type": {"type": "string", "enum": COVERAGE_TYPES,
                          "description": "medi_medi = plan for people with both Medicare and Medi-Cal (e.g. D-SNP / Medi-Medi plan); "
                                         "medi_cal_mc = Medi-Cal managed care plan; covered_ca = plan bought through Covered California"},
        "plan_name": SN,
        "member_id": {**SN, "description": "Health plan member/subscriber ID. NOT the Medicare ID: a 'Medicare ID' or 'Medicare Number' always goes in mbi"},
        "mbi": {**SN, "description": "Medicare Beneficiary Identifier exactly as printed, including any typo"},
        "medi_cal_cin": SN, "auth_number": SN,
    }),
    "household": {"anyOf": [obj({"size": {"type": "integer"}, "monthly_income": {"type": "number"}}), {"type": "null"}],
                  "description": "Only if a financial-screening section is filled in"},
    "low_confidence_fields": {"type": "array", "items": S,
                              "description": "Dotted paths of fields you could not read with confidence, e.g. 'insurance.mbi'"},
    "notes": {**S, "description": "One short sentence on anything unusual about the document"},
})

PROMPT = """You are the intake assistant at a specialty medical group. The images are one faxed referral
packet (all pages). Transcribe it into the JSON schema.

Rules:
- Copy identifiers (NPI, Medicare ID, member ID, Medi-Cal CIN, auth number, ICD-10 codes) EXACTLY as printed,
  character by character. Never correct a value that looks wrong; downstream checks need the raw value.
  If a letter vs digit is genuinely ambiguous (O vs 0, I vs 1), transcribe what is printed and list the field
  in low_confidence_fields.
- If the same ID appears on the form and on a card copy, use the card and note any disagreement in notes.
- Use null for anything blank or missing. Do not infer values that are not written.
- Dates: convert to ISO YYYY-MM-DD.
- Split addresses into street / city / ZIP.
- Translate the reason for referral to English if it is written in another language.
"""


def pdf_to_images(path, dpi=150):
    doc = pdfium.PdfDocument(str(path))
    out = []
    for page in doc:
        img = page.render(scale=dpi / 72).to_pil().convert("L")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def extract(path, model, client=None):
    client = client or OpenAI()
    images = pdf_to_images(path)
    content = [{"type": "input_text", "text": PROMPT}]
    content += [{"type": "input_image", "image_url": f"data:image/png;base64,{b}", "detail": "high"} for b in images]
    t0 = time.time()
    resp = client.responses.create(
        model=model,
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": "referral_packet", "schema": SCHEMA, "strict": True}},
    )
    elapsed = time.time() - t0
    data = json.loads(resp.output_text)
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
    return data, elapsed, usage
