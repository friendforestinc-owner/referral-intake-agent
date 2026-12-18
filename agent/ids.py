"""Deterministic identifier checks: NPI, Medicare MBI, Medi-Cal CIN, ICD-10-CM.

These run after the model extracts fields. They never trust the model: a value the
model read correctly can still be wrong on the page (a typo by the referring office).
"""
import random
import re

# --- NPI: 10 digits, Luhn check digit computed over "80840" + first 9 digits (CMS spec) ---

def _luhn_sum(digits: str) -> int:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:  # rightmost digit of the payload is doubled
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total


def npi_check_digit(first9: str) -> int:
    return (10 - _luhn_sum("80840" + first9) % 10) % 10


def npi_valid(npi: str | None) -> bool:
    if not npi or not re.fullmatch(r"[12]\d{9}", npi):
        return False
    return npi_check_digit(npi[:9]) == int(npi[9])


def make_npi(rng: random.Random) -> str:
    first9 = str(rng.choice([1, 2])) + "".join(str(rng.randint(0, 9)) for _ in range(8))
    return first9 + str(npi_check_digit(first9))


# --- Medicare Beneficiary Identifier (MBI): 11 characters, CMS position rules ---
# Letters S, L, O, I, B, Z are never used. Dashes are for display only.
_A = "ACDEFGHJKMNPQRTUVWXY"          # allowed letters
_AN = _A + "0123456789"
MBI_RE = re.compile(
    r"[1-9][{a}][{an}][0-9][{a}][{an}][0-9][{a}][{a}][0-9][0-9]".format(a=_A, an=_AN)
)


def normalize_mbi(mbi: str | None) -> str | None:
    return re.sub(r"[\s-]", "", mbi).upper() if mbi else None


def mbi_valid(mbi: str | None) -> bool:
    m = normalize_mbi(mbi)
    return bool(m and MBI_RE.fullmatch(m))


def make_mbi(rng: random.Random) -> str:
    pick = rng.choice
    s = (pick("123456789") + pick(_A) + pick(_AN) + pick("0123456789") + pick(_A) + pick(_AN)
         + pick("0123456789") + pick(_A) + pick(_A) + pick("0123456789") + pick("0123456789"))
    return f"{s[:4]}-{s[4:7]}-{s[7:]}"


# --- Medi-Cal Client Index Number (CIN): 8 digits + 1 letter, as printed on the BIC ---
CIN_RE = re.compile(r"\d{8}[A-Z]")


def cin_valid(cin: str | None) -> bool:
    return bool(cin and CIN_RE.fullmatch(cin.replace(" ", "").upper()))


# --- ICD-10-CM code shape: letter, digit, alnum, optional dot + 1-4 alnum ---
ICD10_RE = re.compile(r"[A-TV-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?")


def icd10_valid(code: str | None) -> bool:
    return bool(code and ICD10_RE.fullmatch(code.strip().upper()))
