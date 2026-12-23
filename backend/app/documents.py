"""Papers HerEvo writes for her: applications and letters filled from the conversation, with her name, address
and phone number always left blank for her to write by hand (HerEvo never asks for or stores them)."""
from __future__ import annotations

from collections import defaultdict

from . import db
from .localtime import label
from .money import totals_text

BLANK = "______________"
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
INTRO = {
    "bn": "আপনার কাগজটি নিচে লিখে দিয়েছি। নাম, ঠিকানা ও স্বাক্ষরের ঘর নিজে পূরণ করে ছাপিয়ে বা দেখিয়ে নিয়ে যান।",
    "en": "I have written your paper below. Fill in your name, address and signature by hand, then print it or show it at the office.",
    "sw": "Nimeandika barua yako hapa chini. Jaza jina, anwani na sahihi kwa mkono, kisha uichapishe au uionyeshe ofisini.",
    "es": "Escribí su documento aquí abajo. Llene a mano su nombre, dirección y firma, y luego imprímalo o muéstrelo en la oficina.",
}


def _fill(template: str, fields: dict[str, str]) -> str:
    values = defaultdict(lambda: BLANK, {k: v for k, v in fields.items() if v and v.strip()})
    return template.format_map(values).strip()


def _income_fields(uid: str, lang: str) -> dict[str, str]:
    rows = db.ledger(uid)
    if not rows:
        return {"period": BLANK, "count": "0", "total": "0", "lines": "—"}
    lines = [f"• {label(r['created_at'], lang, True)}: {r['product'] or '—'}, {float(r['amount']):,.0f} {r['currency']}" for r in rows]
    out = {"period": f"{label(rows[0]['created_at'], lang, True)} – {label(rows[-1]['created_at'], lang, True)}", "count": str(len(rows)),
           "total": totals_text(rows), "lines": "\n".join(lines)}
    if lang == "bn":
        out = {k: v.translate(BN_DIGITS) for k, v in out.items()}
    return out


# Her own sales as a paper. Nothing in it depends on a country's law, so every country has it (the Bangladesh pack
# carries its own reviewed wording for Bangla and English).
INCOME_STATEMENT = {
    "title": {"en": "Income record", "sw": "Rekodi ya mapato", "es": "Registro de ingresos"},
    "en": ("Sales she recorded herself in HerEvo\nPeriod: {period}\nNumber of sales: {count}\nTotal income: {total}\n\n"
           "Details:\n{lines}\n\nNote: she recorded these sales herself in HerEvo; this is not an official certificate.\n"
           "Name: ______________    Signature or thumbprint: ______________"),
    "sw": ("Mauzo aliyoyaandika mwenyewe kwenye HerEvo\nKipindi: {period}\nIdadi ya mauzo: {count}\nJumla ya mapato: {total}\n\n"
           "Maelezo:\n{lines}\n\nKumbuka: aliandika mauzo haya mwenyewe kwenye HerEvo; hiki si cheti rasmi.\n"
           "Jina: ______________    Sahihi au alama ya kidole: ______________"),
    "es": ("Ventas que ella misma anotó en HerEvo\nPeriodo: {period}\nNúmero de ventas: {count}\nIngreso total: {total}\n\n"
           "Detalle:\n{lines}\n\nNota: ella misma anotó estas ventas en HerEvo; esto no es un certificado oficial.\n"
           "Nombre: ______________    Firma o huella: ______________"),
}


def template(pack: dict, doc_type: str) -> dict | None:
    own = (pack.get("documents") or {}).get(doc_type)
    if doc_type != "income_statement":
        return own
    own = own or {}
    return {**INCOME_STATEMENT, **own, "title": {**INCOME_STATEMENT["title"], **own.get("title", {})}}


def render(pack: dict, doc_type: str, fields: dict[str, str], lang: str, uid: str | None = None) -> dict | None:
    """{type, title, text, title_en, text_en} in her language and English, or None if the pack has no such paper."""
    tpl = template(pack, doc_type)
    if not tpl:
        return None
    local = lang if lang in tpl else "en"
    f_local, f_en = dict(fields), dict(fields)
    if doc_type == "income_statement" and uid:
        f_local, f_en = _income_fields(uid, local), _income_fields(uid, "en")
    return {"type": doc_type, "title": tpl["title"].get(local) or tpl["title"]["en"], "text": _fill(tpl[local], f_local),
            "title_en": tpl["title"]["en"], "text_en": _fill(tpl["en"], f_en), "language": local}
