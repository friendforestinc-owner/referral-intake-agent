"""Step 3: draft the one message that moves the packet forward.

Follow-up is where intake time really goes: an incomplete referral usually takes two or three
rounds of calls and faxes. The fax to the referring office asks for everything missing in ONE message;
it is assembled from rule text (no model), so every request traces to a check. The model writes only the
patient texts, where writing in the patient's own language is the point.
Drafts are never sent automatically; staff approve them.
"""
from openai import OpenAI


def _name(pt):
    """Forms often print surnames in capitals; texts should not shout. O'NEILL -> O'Neill."""
    parts = [pt.get("first_name") or "", pt.get("last_name") or ""]
    return " ".join(w.title() if w.isupper() or w.islower() else w for w in parts if w).strip() or "the patient"

GUIDE = """Write ONE short message. Plain text, no markdown. Never promise eligibility, approval or coverage;
say "may qualify" at most. Never include more personal data than needed: patient name + date of birth is
enough to identify the referral. Write names in normal capitalization (Ana Gutierrez, not GUTIERREZ). In any language, keep the patient's name
exactly as written in English letters: never transliterate it, never guess gender, no Mr./Ms./先生/小姐 or other
gendered titles.
Faxes are signed "Intake team, Diablo Valley Specialty Group, fax 925-555-0100".
Texts to patients are signed "- Diablo Valley Specialty Group" (translated naturally if not English), never
mention diagnoses or reasons for the referral, and for Cantonese speakers use Traditional Chinese characters."""


def _patient_update(packet, queue, lang, who):
    spec = packet.get("referral", {}).get("specialty") or "specialist"
    what = ("we are getting your health plan's approval" if queue == "NEEDS_AUTH"
            else "we asked your doctor's office for a few details")
    return ("sms_to_patient", lang,
            f"Draft an SMS (max 240 characters) in {lang} to {who}: we received the {spec} referral; {what}; "
            f"we will call to schedule as soon as that is done. No action needed from them.")


def build_requests(queue, packet, findings):
    pt = packet.get("patient") or {}
    who = _name(pt)
    lang = pt.get("preferred_language") or "English"
    first = build_request(queue, packet, findings)
    out = [first] if first[0] else []
    if queue in ("NEEDS_INFO", "NEEDS_AUTH"):
        out.append(_patient_update(packet, queue, lang, who))
    return out


def build_request(queue, packet, findings):
    pt, rp = packet.get("patient") or {}, packet.get("referring_provider") or {}
    who = _name(pt)
    dob = pt.get("dob") or "DOB not provided"
    items = "\n".join(f"- {f['message']}" for f in findings)
    lang = pt.get("preferred_language") or "English"
    if queue in ("NEEDS_INFO", "NEEDS_AUTH"):
        return "fax_to_referring_office", "English", None  # built from rule text, see fax_text()
    if queue == "COVERAGE_ASSIST":
        return "sms_to_patient", lang, (
            f"Draft an SMS (max 320 characters) in {lang} to {who}. Their specialist referral was received. "
            f"They have no insurance on file. Offer a free call with our enrollment specialist to look at coverage options "
            f"before the visit. Context for you only (do not quote numbers): {items}")
    if queue == "READY":
        spec = packet.get("referral", {}).get("specialty") or "specialist"
        urgent = packet.get("referral", {}).get("urgency") == "urgent"
        return "sms_to_patient", lang, (
            f"Draft an SMS (max 280 characters) in {lang} to {who}: we received the {spec} referral and will call within "
            f"{'1 business day' if urgent else '2 business days'} to schedule; they can reply with good times to call.")
    return None, None, None


def fax_letterhead(packet):
    """Built in code, not by the model: who it goes to and which patient it is about must be exact."""
    rp, pt, ref = packet.get("referring_provider") or {}, packet.get("patient") or {}, packet.get("referral") or {}
    return (f"TO: {rp.get('practice') or 'Referring office'}, {rp.get('name') or ''} | fax {rp.get('fax') or 'n/a'}\n"
            f"RE: {ref.get('specialty') or ''} referral for {_name(pt)}, DOB {pt.get('dob') or 'not provided'}\n\n")


def fax_text(packet, findings):
    """Outbound requests to a provider's office are templated, not generated: every word traces to a rule."""
    asks = [f["ask"] for f in findings if f.get("ask")]
    body = "\n".join(f"{i}. {a}" for i, a in enumerate(asks, 1))
    return (fax_letterhead(packet) + "We need the following before we can schedule this patient:\n\n" + body +
            "\n\nPlease send everything in one reply. Thank you.\n\nIntake team, Diablo Valley Specialty Group | fax 925-555-0100")


def draft(queue, packet, findings, model, client=None):
    """Returns (list of drafts, token usage)."""
    client = client or OpenAI()
    drafts, usage = [], {"input_tokens": 0, "output_tokens": 0}
    for kind, lang, ask in build_requests(queue, packet, findings):
        if kind == "fax_to_referring_office":
            drafts.append({"kind": kind, "language": lang, "text": fax_text(packet, findings), "source": "template"})
            continue
        resp = client.responses.create(model=model, input=[{"role": "system", "content": GUIDE},
                                                           {"role": "user", "content": ask}])
        drafts.append({"kind": kind, "language": lang, "text": resp.output_text.strip(), "source": "model"})
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens
    return drafts, usage
