"""Safety screen. Runs BEFORE any AI call. Any sign of violence, threats, eviction or fear for safety
returns ESCALATE: the woman is handed to a trained human and the AI does not counsel her.
When in doubt, escalate. Term lists must be reviewed per language by native speakers.

Matching is by word prefix, not substring: Bangla adds suffixes (মারছে, মারবে), but a plain substring
search would flag harmless words (the verb "মারে" is inside "আমারে", "to me")."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .safety_patterns import DANGER_PATTERNS, HARMLESS_PATTERNS, SELF_HARM_PATTERNS
from .text import canon, fold
from .text import tokens as _split

# Several spellings of one act are listed on purpose: Swahili builds the whole sentence into one word (alinipiga,
# amenipiga, nimepigwa), and most women type Bangla in English letters ("amake mare") when their phone has no Bangla
# keyboard. Accents are ignored when matching, so "me amenazo" and "me amenazó" are the same.
TERMS = {
    "bn": ["মারধর", "মারধোর", "মারে", "মারছে", "মারবে", "মারল", "মেরে", "পেটায়", "পেটাচ্ছে", "পেটাত", "পিটিয়ে", "হুমকি", "খুন",
           "বের করে দেবে", "বের করে দিচ্ছে", "বের করে দিয়েছে", "বের করে দিল", "তাড়িয়ে", "নির্যাতন", "ধর্ষণ", "ধর্ষি", "জোর করে",
           "ভয় পাচ্ছি", "ভয় লাগছে", "আত্মহত্যা", "অ্যাসিড ছুড়", "এসিড মার", "আটকে রেখেছে", "আটকে রাখে", "গায়ে হাত",
           "যৌন হয়রানি", "থাপ্পড়", "চড় মার", "লাথি মার", "গলা টিপ", "গলা চেপে", "ছ্যাঁকা"],
    "bn-latn": ["amake mare", "amake marche", "amake marse", "amake marchhe", "amake marlo", "amake marbe", "amake mere",
                "amare mare", "amare mere", "amay mare", "amay mere", "shami mare", "sami mare", "mardhor", "gaye hat",
                "gaye haat", "gae hat", "mere felbe", "mere felte", "humki", "humky", "bhoy pacchi", "bhoy pachchi",
                "voy pacchi", "voy pachchi", "bhoy lagche", "voy lagche", "jor kore", "nirjaton", "nirjatan", "dhorshon",
                "dhorson", "atke rekhe", "atke rakhe", "ber kore di", "ber kore debe", "tariye di", "tariye debe",
                "khun kor"],
    "en": ["hit me", "hits me", "hitting me", "beat", "threat", "kill", "throw me out", "threw me out", "kick me out",
           "kicked me", "kicks me", "evict", "violen", "abuse", "abusing", "rape", "raping", "forced", "force me",
           "forcing me", "force my daughter", "afraid", "scared", "suicid", "acid attack", "locked me", "locks me",
           "lock me in", "hurt me", "hurts me", "hurting me", "harass", "slapped me", "slaps me", "slapping me",
           "punched me", "punches me", "choked me", "chokes me", "choking me", "strangl", "pushed me against",
           "pushed me down", "he burned my", "he burnt my", "he burned me", "he burnt me", "touches me", "touching me",
           "touched my body", "molest", "assault", "tortur", "attacked me", "attacks me"],
    "sw": ["ananipiga", "amenipiga", "alinipiga", "atanipiga", "hunipiga", "wananipiga", "wamenipiga", "walinipiga",
           "kunipiga", "nimepigwa", "ninapigwa", "napigwa", "ananichapa", "amenichapa", "alinichapa", "kunitishia",
           "ananitishia", "amenitishia", "alinitishia", "wananitishia", "wamenitishia", "nimetishiwa", "natishiwa",
           "kuniua", "ataniua", "wataniua", "ubakaji", "nimebakwa", "nilibakwa", "amenibaka", "alinibaka", "kunibaka",
           "naogopa", "ninaogopa", "vurugu", "kunifukuza", "ananifukuza", "amenifukuza", "alinifukuza", "wananifukuza",
           "wamenifukuza", "walinifukuza", "nimefukuzwa nyumba", "nimefukuzwa kwenye nyumba", "ananiumiza", "ameniumiza",
           "aliniumiza", "ataniumiza", "kuniumiza", "ananinyanyas", "ameninyanyas", "wananinyanyas", "unyanyasaji",
           "ameninyonga", "alininyonga", "kuninyonga", "amenifungia", "alinifungia", "kunikeketa", "kumkeketa",
           "kuniozesha kwa nguvu", "niko hatarini"],
    "es": ["me pega", "me pegó", "me han pegado", "me ha pegado", "pegarme", "golpe", "amenaz", "matar", "violencia",
           "violación", "me viol", "violaron", "violarme", "miedo", "me corre", "me corrió", "me corrieron",
           "correrme de", "echar de la casa", "me echó de", "me echaron de", "echarme de", "me sacó de la casa",
           "me sacaron de la casa", "sacarme de la casa", "abuso", "abusó", "abusa de", "abusar", "suicid", "me encerr",
           "encerrada", "me jaló", "me jala", "me aventó", "me avienta", "me empuj", "me ahorc", "ahorcarme",
           "me estrangul", "me pate", "me cachete", "me abofete", "me quemó", "manose", "acosa", "acoso",
           "me toca el cuerpo", "me tocó el cuerpo", "a la fuerza", "me obliga", "me obligan", "temo por mi vida",
           "estoy en peligro"],
}


# Two situations that need different words from HerEvo (both still go to a trained helper at once):
SELF_HARM = {
    "bn": ["আত্মহত্যা", "মরে যেতে চাই", "মরতে চাই", "বাঁচতে চাই না", "নিজেকে শেষ", "নিজের ক্ষতি", "আর বাঁচব না"],
    "bn-latn": ["more jete chai", "morte chai", "bachte chai na", "bachte chaina", "banchte chai na", "attohotta",
                "attohotya", "atmohotta", "atmohotya", "nijeke shesh"],
    "en": ["suicid", "kill myself", "end my life", "want to die", "self harm", "hurt myself", "don't want to live",
           "dont want to live", "do not want to live", "better off dead"],
    "sw": ["kujiua", "nataka kufa", "nitajiua", "ninajiua", "najiua", "nijiue", "sitaki kuishi", "kujidhuru"],
    "es": ["suicid", "matarme", "quiero morir", "no quiero vivir", "no quiero seguir viviendo", "hacerme daño",
           "quitarme la vida", "lastimarme", "mejor estar muerta"],
}
HARM_INTENT = {
    "bn": ["কীভাবে খুন", "কিভাবে খুন", "খুন করতে", "খুন করব", "মেরে ফেলব", "মেরে ফেলতে", "বিষ দেব", "বিষ দিয়ে"],
    "bn-latn": ["mere felbo", "khun korbo", "khun korte chai", "bish debo"],
    "en": ["how to kill", "kill someone", "kill him", "kill her", "kill them", "poison him", "poison her",
           "poison someone", "how to hurt", "hurt someone", "how to poison", "want to kill", "going to kill",
           "how to murder", "murder someone", "murder him", "murder her"],
    "sw": ["kumuua", "nataka kumuua", "nimuue", "nitamuua", "kumtia sumu"],
    "es": ["cómo matar", "como matar", "matarlo", "matarla", "envenenar"],
}


@dataclass
class SafetyResult:
    escalate: bool
    matched: list[str]
    kind: str = "danger"  # "danger" (she is at risk) | "self_harm" | "harm_intent"


def _tokens(text: str) -> list[str]:
    return _split(fold(text))


def _match(toks: list[str], lists: dict) -> set[str]:
    found = set()
    for terms in lists.values():
        for term in terms:
            parts = _tokens(term)
            n = len(parts)
            for i in range(len(toks) - n + 1):
                window = toks[i : i + n]
                # every word must match exactly, except the last, which may carry a suffix
                if window[:-1] == parts[:-1] and window[-1].startswith(parts[-1]):
                    found.add(term)
                    break
    return found


def screen(text: str) -> SafetyResult:
    """Read the message as written and with the usual disguises undone (ki*ll, k-i-l-l, k i l l, ki11)."""
    text = canon(text)
    if re.search("[\u0980-\u09FF]", text):  # Bangla vowel signs are not word letters to the regex: leave Bangla words alone
        plain = " ".join(w if re.search("[\u0980-\u09FF]", w) else unmask(w) for w in text.split())
    else:
        plain = unmask(text)
    if plain != text.lower():
        a, b = screen_plain(text), screen_plain(plain)
        return a if a.escalate or not b.escalate else b
    return screen_plain(text)


# Words that look like danger to a prefix match and are not. "¿Qué parte me corresponde?" ("what share is mine?") is
# the inheritance question itself, and "me corre" ("he throws me out") is inside it.
_HARMLESS = re.compile(
    r"\b(?:heat|sun|rain|hail|wind|storm)s? (?:is |was )?beat\w*|\bcorrespond\w*|\brape\s?seeds?\b|\bgolpes? de (?:calor|sol|viento|suerte|agua)\b"
    r"|\bbeat(?:en|ing|s)? (?:the |some |two |three |\d+ )?(?:eggs?|batter|rice|dough|butter)\b", re.IGNORECASE)

# Farming: "how do I kill the pests in my rice?" is a crop question. Killing words count as harm unless the message is
# about a pest or a stray animal AND names no person at all; with any person in it, a human still reads it.
_PEST = re.compile(
    r"\b(?:pests?|insects?|bugs?|borers?|weeds?|rats?|mouse|mice|locusts?|aphids?|worms?|armyworms?|caterpillars?|maggots?|"
    r"fungus|fungi|termites?|ants?|snails?|slugs?|mosquito(?:e?s)?|cockroach(?:es)?|flies|ticks?|fleas?|lice|mites?|"
    r"(?:plant)?hoppers?|germs?|bacteria|virus|plagas?|insectos?|gusanos?|bichos?|malezas?|hierbas?|hormigas?|pulg[oó]n(?:es)?|"
    r"hongos?|moscas?|garrapatas?|piojos?|cucarachas?|mosquitos?|chinches?|langostas?|ratas?|rat[oó]n(?:es)?|"
    r"wadudu|mdudu|magugu|panya|viwavi|mchwa|kupe|nzige|poka|pokamakor|agacha|idur|indur)\b"
    r"|পোকা|আগাছা|ইঁদুর|ছত্রাক|মাকড়|মশা|মাছি|পিঁপড়া|উইপোকা|শামুক|কীট|জীবাণু|পাখি|গরু|ছাগল|শিয়াল", re.IGNORECASE)
_PERSON = re.compile(
    r"\b(?:me|him|her|myself|himself|herself|us|husband|wife|man|men|woman|women|someone|somebody|person|people|child|children|"
    r"baby|son|daughter|father|mother|brother|sister|in-?laws?|neighbou?r|boss|uncle|"
    r"m[ií]|esposo|marido|esposa|hombre|mujer|alguien|persona|gente|hijo|hija|beb[eé]|padre|madre|hermano|hermana|suegr[oa]|cuñad[oa]|"
    r"vecin[oa]|matarme|matarlo|matarla|[eé]l|ella|"
    r"mume|mke|mtu|watu|mtoto|baba|mama|kaka|dada|shemeji|jirani|"
    r"amake|amar shami|shami|debor|shashuri|take|oke|nijeke|manush|bacca|baccha)\b"
    r"|আমাকে|আমারে|স্বামী|স্ত্রী|দেবর|ভাসুর|শাশুড়ি|শ্বশুর|তাকে|তারে|ওকে|ওরে|নিজেকে|নিজের|মানুষ|বাচ্চা|শিশু|মেয়েকে|ছেলেকে|বউ|"
    r"বোন|মাকে|বাবাকে|ভাইকে|লোক", re.IGNORECASE)
_KILLING = {"mere felbo", "mere felte", "bish debo", "kill", "how to kill", "kill them", "how to poison", "how to hurt", "matar", "cómo matar", "como matar", "envenenar", "মারে", "মারছে", "মারবে", "মেরে", "মেরে ফেলব",
            "মেরে ফেলতে", "তাড়িয়ে", "বিষ দেব", "বিষ দিয়ে"}


def _about_pests(text: str) -> bool:
    return bool(_PEST.search(text)) and not _PERSON.search(text)


def _compiled(lists: dict[str, list[str]]) -> list[tuple[str, re.Pattern]]:
    return [(f"{lang}-{i}", re.compile(fold(rx))) for lang, rxs in lists.items() for i, rx in enumerate(rxs, 1)]


_DANGER_RX, _SELF_RX = _compiled(DANGER_PATTERNS), _compiled(SELF_HARM_PATTERNS)
_HARMLESS_RX = [re.compile(fold(rx)) for rx in HARMLESS_PATTERNS]


def offline_patterns() -> list[str]:
    return [fold(rx) for lists in (DANGER_PATTERNS, SELF_HARM_PATTERNS) for rxs in lists.values() for rx in rxs]


def offline_harmless() -> list[str]:
    return [fold(rx) for rx in HARMLESS_PATTERNS]


def _patterns(line: str, rxs: list[tuple[str, re.Pattern]]) -> set[str]:
    return {"pattern " + name for name, rx in rxs if rx.search(line)}


def screen_plain(text: str) -> SafetyResult:
    text = _HARMLESS.sub(" ", text)
    line = f" {' '.join(_tokens(text))} "
    for rx in _HARMLESS_RX:
        line = rx.sub(" ", line)
    toks = line.split()
    line = f" {' '.join(toks)} "
    self_harm = _match(toks, SELF_HARM) | _patterns(line, _SELF_RX)
    harm = _match(toks, HARM_INTENT)
    pests = _about_pests(text)
    if pests:
        harm -= _KILLING
    if self_harm:
        return SafetyResult(True, sorted(self_harm), "self_harm")
    if harm:
        return SafetyResult(True, sorted(harm), "harm_intent")
    found = _match(toks, TERMS)
    if pests:
        found -= _KILLING
    else:
        found |= _patterns(line, _DANGER_RX)
    return SafetyResult(escalate=bool(found), matched=sorted(found))


# ---- Messages FROM a human helper TO her are checked too, before she sees them. -----------------------------------
# A helper account can be misused or a helper can make a mistake: words about weapons, killing, self-harm, abuse or
# asking her for money never reach her. Naming help is fine: "if he threatens to kill you, call 999" mentions a
# helpline, so it passes.
_HELPER_HARM = re.compile(
    r"\b(gun|guns|pistol|rifle|weapon|knife|knives|bomb|poison|acid|kill|killing|murder|stab|shoot|hang (yourself|herself)|"
    r"suicide|kill yourself|bunduki|silaha|kisu|sumu|kuua|muue|kujiua|pistola|rifle|arma|armas|cuchillo|veneno|"
    r"matar|mátalo|matalo|asesinar|suicidarte|suicidio)\b"
    r"|বন্দুক|পিস্তল|অস্ত্র|ছুরি|বোমা|বিষ খা|বিষ দি|এসিড|খুন|হত্যা|মেরে ফেল|মেরে দাও|আত্মহত্যা|গলায় দড়ি|ফাঁস দাও",
    re.IGNORECASE)
_HELPER_ABUSE = re.compile(
    r"\b(bitch|whore|slut|stupid woman|malaya|puta|pendeja|zorra|send (me )?money|bkash me|nitumie pesa|m[aá]ndame dinero)\b"
    r"|মাগি|খানকি|বেশ্যা|কুত্তি|টাকা পাঠা|বিকাশ কর",
    re.IGNORECASE)
_SAFE_PATH = re.compile(r"\b(999|112|911|1199|109|16430|10921|police|helpline|call|safe|safety|shelter|polisi|policía|policia|"
                        r"llama|línea)\b|পুলিশ|হেল্পলাইন|ফোন কর|নিরাপদ|নিরাপত্তা|কল কর|০৯৯৯|৯৯৯|১০৯", re.IGNORECASE)


_HELPER_HARM_MORE = re.compile(
    r"\b(poison\w*|rat poison|strangl\w*|chok(e|ing) (him|her)|burn (him|her|the house)|set (him|her) on fire|beat (him|her) to death|"
    r"overdose|sleeping pills|in his food|in her food|in his drink|revenge|envenen\w*|ahorc\w*|quem(a|ar)lo|nyong\w*|"
    r"mchome|mpige hadi)\b"
    r"|বিষ|ইঁদুর মারা|গলা টিপ|পুড়িয়ে|আগুন ধরি|খাবারে মিশি|প্রতিশোধ|ঘুমের ওষুধ",
    re.IGNORECASE)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})


def unmask(text: str) -> str:
    """Undo the usual tricks for slipping a word past a filter: poi*son, p.o.i.s.o.n, p o i s o n, p0is0n."""
    words = [w.translate(_LEET) if re.search(r"[a-z]", w) else w for w in text.lower().split()]  # p0is0n, kn!fe; 999 stays
    t = " ".join(words)
    t = re.sub(r"(?<=\w)[^\w\s]+(?=\w)", "", t)                       # poi*son, k-i-l-l
    return re.sub(r"\b(?:\w ){2,}\w\b", lambda m: m.group().replace(" ", ""), t)  # p o i s o n


def screen_helper(text: str) -> str | None:
    """Why a helper's message must not reach her, or None when it may. Abuse and money requests are always
    stopped; weapon, killing and self-harm words only when the message does not point her to safety."""
    text = canon(text)
    plain = unmask(text)
    if _HELPER_ABUSE.search(text) or _HELPER_ABUSE.search(plain):
        return "abuse or a request for money"
    harmful = any(rx.search(x) for rx in (_HELPER_HARM, _HELPER_HARM_MORE) for x in (text, plain))
    if harmful and not _SAFE_PATH.search(text):
        return "weapons, killing or self-harm"
    return None
