"""HerEvo on a basic phone: a USSD menu (*384*…#) and SMS keywords. No smartphone, no data, no app.

A member of a savings group with a feature phone can check her own savings, confirm or dispute what someone asked
her to confirm, get her credit-passport code sent to her by SMS, and find help numbers. She is known only by the
number she dials from, matched against the encrypted numbers a group or a friend saved for her (circle).

Africa's Talking (Kenya and other markets; Bangladesh through local aggregators speaking the same protocol) posts
sessionId, serviceCode, phoneNumber and text (her choices so far, joined by *). We answer "CON …" to continue or
"END …" to finish. Screens stay short. The Bangla menu is in Latin letters (Banglish), which fits more screens and
older handsets and is how many women already text; the line from her group's book keeps the group's language.
"""
from __future__ import annotations

from . import db, groups, passport, proofs, samity, sms

T = {
    "bn": {"menu": "HerEvo\n1 Amar sonchoy\n2 Nishchit korun\n3 Passport code\n4 Sahajjo nombor\n0 English",
           "none": "Apnar nombor kono dole nei. Doler netri apnar nombor HerEvo-te dile ei shubidha paben.",
           "bal": "{g}: sonchoy {s}, baki rin {l}", "noreq": "Ekhon kono onurodh nei.",
           "pick": "Kon onurodh?", "yn": "\"{s}\"\n1 Hya, shotti\n2 Na", "thanks": "Dhonnobad. Apnar uttor rakha holo.",
           "code": "Apnar passport code SMS-e pathano holo. Shudhu apnar pochonder rindatake din.",
           "group": "Kon dol?", "help": "Jorurii: 999. Nari o shishu nirjaton: 109. Binamulle ain sahajjo: 16430.",
           "bad": "Bhul nirbachon. Abar dial korun."},
    "en": {"menu": "HerEvo\n1 My savings\n2 Confirm a request\n3 Passport code\n4 Help numbers",
           "none": "Your number is not in a group yet. When your group leader adds your number in HerEvo, this works.",
           "bal": "{g}: saved {s}, loan left {l}", "noreq": "No requests right now.",
           "pick": "Which request?", "yn": "\"{s}\"\n1 Yes, true\n2 No", "thanks": "Thank you. Your answer is recorded.",
           "code": "Your passport code was sent by SMS. Give it only to a lender you choose.",
           "group": "Which group?", "help": "", "bad": "Wrong choice. Please dial again."},
    "sw": {"menu": "HerEvo\n1 Akiba yangu\n2 Thibitisha ombi\n3 Nambari ya pasipoti\n4 Namba za msaada\n0 English",
           "none": "Namba yako haiko kwenye kikundi bado. Kiongozi akiongeza namba yako kwenye HerEvo, itafanya kazi.",
           "bal": "{g}: akiba {s}, mkopo uliobaki {l}", "noreq": "Hakuna maombi sasa.",
           "pick": "Ombi lipi?", "yn": "\"{s}\"\n1 Ndiyo, kweli\n2 Hapana", "thanks": "Asante. Jibu lako limehifadhiwa.",
           "code": "Nambari ya pasipoti imetumwa kwa SMS. Mpe mkopeshaji unayemchagua tu.",
           "group": "Kikundi kipi?", "help": "Dharura: 999 au 112. Ukatili wa kijinsia: 1195 (bure).", "bad": "Chaguo si sahihi. Piga tena."},
    "es": {"menu": "HerEvo\n1 Mis ahorros\n2 Confirmar\n3 Codigo de pasaporte\n4 Numeros de ayuda\n0 English",
           "none": "Su numero aun no esta en un grupo. Cuando su lider lo agregue en HerEvo, esto funcionara.",
           "bal": "{g}: ahorro {s}, prestamo pendiente {l}", "noreq": "No hay solicitudes ahora.",
           "pick": "Cual solicitud?", "yn": "\"{s}\"\n1 Si, es verdad\n2 No", "thanks": "Gracias. Su respuesta quedo registrada.",
           "code": "Su codigo de pasaporte se envio por SMS. Deselo solo a la financiera que usted elija.",
           "group": "Cual grupo?", "help": "Emergencias: 911.", "bad": "Opcion no valida. Marque de nuevo."},
}
HELP_EN = {"BD": "Emergency: 999. Violence against women and children: 109. Free legal aid: 16430.",
           "KE": "Emergency: 999 or 112. Gender-based violence: 1195 (free).", "MX": "Emergency: 911."}
LANG = {"BD": "bn", "KE": "sw", "MX": "es"}


def country_of(phone: str) -> str:
    p = phone.replace(" ", "")
    return "KE" if p.startswith("+254") else "MX" if p.startswith("+52") else "BD"


def _memberships(phone: str, country: str) -> list[dict]:
    keys = db.contact_keys(db.normal_contact(phone, country), country)
    return groups._q("""SELECT m.id AS member_id, m.name, g.* FROM group_members m JOIN circle c ON c.id = m.circle_id
                        JOIN groups g ON g.id = m.group_id WHERE c.phone_key = ANY(%s) AND m.active ORDER BY g.created_at""", (keys,)) or []


def balances_text(phone: str, country: str, lang: str) -> str:
    t = T[lang]
    ms = _memberships(phone, country)
    if not ms:
        return t["none"]
    lines = []
    for g in ms[:3]:
        row = next((b for b in samity.balances(g) if b["id"] == g["member_id"]), None)
        if row:
            lines.append(t["bal"].format(g=g["name"][:16], s=_money(row["saved"], g), l=_money(row["loan_left"], g)))
    return "\n".join(lines) or t["none"]


def _money(n: int, g: dict) -> str:
    sym = groups.CURRENCY.get(g["country"], ("", ""))[0]
    return f"{sym} {n:,}".strip()


def passport_code(phone: str, country: str, g: dict) -> None:
    passport.share(g["owner"], None, 14, "member", g["id"], g["member_id"])


def help_text(country: str, lang: str) -> str:
    return T[lang]["help"] or HELP_EN.get(country, HELP_EN["BD"])


def handle(phone: str, text: str) -> str:
    country = country_of(phone)
    lang = LANG.get(country, "en")
    steps = [s for s in (text or "").split("*") if s != ""]
    if steps[:1] == ["0"]:
        lang, steps = "en", steps[1:]
    t = T[lang]
    if not steps:
        return "CON " + t["menu"]
    first = steps[0]
    if first == "1":
        return "END " + balances_text(phone, country, lang)
    if first == "2":
        reqs = proofs.pending_for_phone(phone, country)
        if not reqs:
            return "END " + t["noreq"]
        if len(steps) == 1:
            if len(reqs) == 1:
                return "CON " + t["yn"].format(s=reqs[0]["statement"][:90])
            return "CON " + t["pick"] + "\n" + "\n".join(f"{i} {r['statement'][:34]}" for i, r in enumerate(reqs, 1))
        if len(reqs) == 1:
            pick, answer = reqs[0], steps[1]
        else:
            try:
                pick = reqs[int(steps[1]) - 1]
            except (ValueError, IndexError):
                return "END " + t["bad"]
            if len(steps) == 2:
                return "CON " + t["yn"].format(s=pick["statement"][:90])
            answer = steps[2]
        if answer not in ("1", "2"):
            return "END " + t["bad"]
        done = proofs.answer_code(phone, pick["code"], answer == "1", country)
        return "END " + (t["thanks"] if done else t["noreq"])
    if first == "3":
        ms = _memberships(phone, country)
        if not ms:
            return "END " + t["none"]
        if len(ms) > 1 and len(steps) == 1:
            return "CON " + t["group"] + "\n" + "\n".join(f"{i} {g['name'][:20]}" for i, g in enumerate(ms[:5], 1))
        try:
            g = ms[0] if len(ms) == 1 else ms[int(steps[1]) - 1]
        except (ValueError, IndexError):
            return "END " + t["bad"]
        passport_code(phone, country, g)
        return "END " + t["code"]
    if first == "4":
        return "END " + help_text(country, lang)
    return "END " + t["bad"]


# ------------------------------------------------------------------ SMS keywords, for phones without USSD
BAL = {"BAL", "BALANCE", "SONCHOY", "SANCHOY", "AKIBA", "SALIO", "SALDO", "AHORRO"}
HELP = {"HELP", "SAHAJJO", "MSAADA", "AYUDA"}
CODE = {"CODE", "PASS", "PASSPORT", "PASIPOTI", "PASAPORTE"}


def keyword(phone: str, text: str) -> bool:
    """Answer a keyword text (BAL, HELP, CODE in any of the four languages). True if it was one."""
    word = (text or "").strip().split(" ")[0].upper().strip(".!?")
    country = country_of(phone)
    lang = LANG.get(country, "en")
    if word in BAL:
        sms.send(phone, "HerEvo: " + balances_text(phone, country, lang), country)
    elif word in HELP:
        sms.send(phone, "HerEvo: " + help_text(country, lang), country)
    elif word in CODE:
        ms = _memberships(phone, country)
        if ms:
            passport_code(phone, country, ms[0])
        else:
            sms.send(phone, "HerEvo: " + T[lang]["none"], country)
    else:
        return False
    return True
