"""Questions about HerEvo itself ("What is HerEvo?", "Is it free?", "Who can see my khata?").

Each has one right answer, HerEvo's own, so it is written here in her language and works even when the AI is down.
A question about HerEvo gets that answer first; a request for the list of topics ("What can you do?") still gets
the country pack's list.
"""
from __future__ import annotations

import re

_ABOUT = re.compile(
    r"\bwhat(?:'s| is| does)\s+(?:this\s+)?(?:herevo|her evo|this app|this application)\b"
    r"|\b(?:tell me|explain)\s+(?:me\s+)?(?:about\s+)?(?:herevo|her evo|this app)\b|\babout herevo\b"
    r"|\bwho (?:are|r) (?:you|u)\b|\bwhat are you\b|\bwhat is herevo (?:for|about)\b"
    r"|herevo\s*(?:কী|কি|কী\?|কি\?)|(?:আপনি|তুমি) কে|এটা কী(?:সের)? অ্যাপ|এটা কি(?:সের)? অ্যাপ|এই অ্যাপ(?:টা)? কী|এই অ্যাপ(?:টা)? কি"
    r"|herevo ni (?:nini|nani)|wewe ni nani|programu hii ni (?:nini|ya nini)"
    r"|qu[ée] es (?:herevo|esta app|esta aplicaci[óo]n)|qui[ée]n eres|qui[ée]n es usted", re.IGNORECASE)

_APP = r"(?:herevo|her evo|this app|the app|this application|you)"
_FREE = re.compile(
    rf"\b(?:is|are)\s+(?:herevo|her evo|this app|the app|you)\s+(?:really\s+)?free\b"
    rf"|\b(?:do|will|must) i (?:have to |need to )?pay (?:for|to use) {_APP}\b"
    r"|\bhow much (?:does|is) (?:herevo|her evo|this app|the app)(?: cost)?\b|\bdoes (?:herevo|this app) cost\b"
    r"|(?:herevo|এই অ্যাপ|অ্যাপটা|অ্যাপটি)\S*\s.{0,20}(?:ফ্রি|বিনামূল্যে|টাকা লাগ)"
    r"|(?:herevo|programu hii)\s.{0,20}(?:bure|bila malipo|gharama|kulipa)"
    r"|(?:herevo|la app|esta app|la aplicaci[óo]n|esta aplicaci[óo]n)\s.{0,20}(?:gratis|gratuit|cuesta|pagar)",
    re.IGNORECASE)

_MINE = r"(?:my|this) (?:khata|data|information|info|messages?|chats?|records?|diary|papers?)"
_PRIVATE = re.compile(
    rf"\bwho (?:can|will|could) (?:see|read) {_MINE}\b|\bis {_MINE} (?:safe|private|secret|secure)\b"
    r"|\bis (?:herevo|this app) (?:safe|private|secure)\b|\bprivacy\b"
    r"|আমার (?:খাতা|তথ্য|কথা|মেসেজ|ডায়েরি)\S*\s.{0,15}(?:কে (?:কে )?দেখ|নিরাপদ|গোপন)"
    r"|nani (?:anaweza|ataweza) kuona (?:daftari|taarifa|ujumbe|mazungumzo)|taarifa zangu (?:ziko |ni )?(?:salama|siri)"
    r"|qui[ée]n (?:puede|podr[áa]) ver (?:mi|mis) (?:libreta|datos|informaci[óo]n|mensajes|conversaciones)"
    r"|mis datos (?:est[áa]n )?(?:seguros|protegidos)|\bprivacidad\b",
    re.IGNORECASE)

ABOUT = {
    "en": "HerEvo is a free helper for women, above all women whose savings, land, work and promises are never "
          "written down. It works in Bangladesh, Kenya and Mexico, in Bangla, Kiswahili, Spanish and English. Speak "
          "or type in your own words, and HerEvo can:\n"
          "• answer questions about your rights, health, farming and money from information with named sources, and show you "
          "where each answer comes from\n"
          "• keep your khata (savings, sales, loans and promises), sealed so no one can change it later\n"
          "• read a paper before you sign it and warn you about dangerous lines\n"
          "• bring in a trained human helper if you are in danger\n"
          "• turn your record into proof: people you choose confirm it from their own phones, and you can give a "
          "lender your credit passport or give legal aid your evidence file, by a code you can cancel\n"
          "• work on a basic phone too, by text or by dialling the HerEvo menu",
    "bn": "HerEvo নারীদের জন্য একটি বিনামূল্যের সহায়ক, বিশেষ করে যাঁদের সঞ্চয়, জমি, কাজ আর প্রতিশ্রুতির কোনো "
          "লিখিত কাগজ থাকে না। এটি বাংলাদেশ, কেনিয়া ও মেক্সিকোতে বাংলা, সোয়াহিলি, স্প্যানিশ ও ইংরেজিতে কাজ করে। "
          "নিজের ভাষায় বলুন বা লিখুন, HerEvo পারে:\n"
          "• আপনার অধিকার, স্বাস্থ্য, চাষাবাদ ও টাকাপয়সা নিয়ে উৎসসহ তথ্য থেকে উত্তর দিতে, আর প্রতিটি উত্তর "
          "কোথা থেকে এসেছে তা দেখাতে\n"
          "• আপনার খাতা রাখতে (সঞ্চয়, বিক্রি, ধার ও প্রতিশ্রুতি), সিল করে, যাতে পরে কেউ বদলাতে না পারে\n"
          "• সই করার আগে কাগজ পড়ে বিপজ্জনক লাইন সম্পর্কে সাবধান করতে\n"
          "• বিপদে পড়লে একজন প্রশিক্ষিত মানুষ সহায়তাকর্মীকে ডেকে আনতে\n"
          "• আপনার হিসাবকে প্রমাণে বদলাতে: আপনার বেছে নেওয়া মানুষেরা নিজের ফোন থেকে তা নিশ্চিত করেন, আর আপনি "
          "এমন কোড দিয়ে ঋণদাতাকে আপনার ঋণ-পাসপোর্ট বা আইনি সহায়তাকে আপনার প্রমাণের ফাইল দিতে পারেন, যা যেকোনো সময় বন্ধ করা যায়\n"
          "• সাধারণ ফোনেও চলতে, মেসেজ পাঠিয়ে বা HerEvo-র মেনুতে ডায়াল করে",
    "sw": "HerEvo ni msaidizi wa bure kwa wanawake, hasa wale ambao akiba, ardhi, kazi na ahadi zao haziandikwi "
          "popote. Inafanya kazi Bangladesh, Kenya na Mexico, kwa Kiswahili, Kibangla, Kihispania na Kiingereza. "
          "Ongea au andika kwa maneno yako, na HerEvo inaweza:\n"
          "• kujibu maswali kuhusu haki zako, afya, kilimo na pesa kutoka kwa taarifa zilizothibitishwa, na "
          "kukuonyesha kila jibu limetoka wapi\n"
          "• kutunza daftari lako (akiba, mauzo, mikopo na ahadi), likiwa limefungwa ili mtu asiweze kulibadilisha "
          "baadaye\n"
          "• kusoma karatasi kabla hujatia sahihi na kukuonya kuhusu sehemu hatari\n"
          "• kukuletea msaidizi wa binadamu aliyefunzwa ukiwa hatarini\n"
          "• kugeuza rekodi yako kuwa uthibitisho: watu unaowachagua wanaithibitisha kwa simu zao, na unaweza kumpa "
          "mkopeshaji pasipoti yako ya mkopo au msaada wa kisheria faili yako ya ushahidi, kwa nambari unayoweza kusimamisha\n"
          "• kufanya kazi hata kwenye simu ya kawaida, kwa ujumbe au kwa kupiga menyu ya HerEvo",
    "es": "HerEvo es una ayuda gratuita para mujeres, sobre todo para quienes no tienen por escrito sus ahorros, su "
          "tierra, su trabajo ni las promesas que les hicieron. Funciona en Bangladés, Kenia y México, en español, "
          "bengalí, suajili e inglés. Hable o escriba con sus propias palabras, y HerEvo puede:\n"
          "• responder preguntas sobre sus derechos, su salud, el campo y el dinero con información con fuentes, y "
          "mostrarle de dónde sale cada respuesta\n"
          "• llevar su libreta (ahorros, ventas, préstamos y promesas), sellada para que nadie pueda cambiarla después\n"
          "• leer un papel antes de que lo firme y avisarle de las partes peligrosas\n"
          "• llamar a una persona capacitada si usted está en peligro\n"
          "• convertir su registro en prueba: personas que usted elige lo confirman desde su propio teléfono, y usted "
          "puede dar a una financiera su pasaporte de crédito o a la ayuda legal su archivo de pruebas, con un código que puede cancelar\n"
          "• funcionar también en un teléfono básico, por mensaje o marcando el menú de HerEvo",
}

FREE = {
    "en": "Yes. HerEvo is free for you. You never pay to ask, to keep your khata or to get help. It is paid for by "
          "organisations that work with women: NGOs pay for the women they serve, and a lender pays each time it "
          "checks a credit passport you chose to share; part of that fee goes back to your savings group. You only need a phone; the "
          "basics work even without internet.",
    "bn": "হ্যাঁ। HerEvo আপনার জন্য বিনামূল্যে। প্রশ্ন করতে, খাতা রাখতে বা সাহায্য পেতে আপনাকে কখনো টাকা দিতে হয় "
          "না। খরচ দেয় নারীদের নিয়ে কাজ করা প্রতিষ্ঠান: এনজিও তাদের সেবা পাওয়া নারীদের জন্য দেয়, আর আপনি যে ঋণ-পাসপোর্ট দেখাতে চান, ঋণদাতা প্রতিবার তা যাচাই করলে টাকা দেয়; সেই টাকার একটা অংশ আপনার সঞ্চয় দলে যায়। শুধু একটা ফোন লাগে; মূল "
          "কাজগুলো ইন্টারনেট ছাড়াও চলে।",
    "sw": "Ndiyo. HerEvo ni bure kwako. Hulipi kamwe kuuliza, kutunza daftari lako au kupata msaada. Inalipiwa na "
          "mashirika yanayofanya kazi na wanawake: NGO hulipia wanawake wanaowahudumia, na mkopeshaji hulipa kila "
          "anapokagua pasipoti ya mkopo uliyochagua kumpa; sehemu ya ada hiyo inarudi kwa kikundi chako cha akiba. Unahitaji simu tu; mambo ya msingi "
          "yanafanya kazi hata bila intaneti.",
    "es": "Sí. HerEvo es gratis para usted. Nunca paga por preguntar, por llevar su libreta ni por recibir ayuda. La "
          "pagan organizaciones que trabajan con mujeres: las ONG pagan por las mujeres que atienden, y una financiera "
          "paga cada vez que consulta un pasaporte de crédito que usted decidió compartir; parte de ese pago vuelve a "
          "su grupo de ahorro. Solo necesita un teléfono; lo "
          "básico funciona incluso sin internet.",
}

PRIVATE = {
    "en": "Your khata, chats and papers are kept privately for you; with an account they are protected by your PIN. "
          "A lender or programme sees your totals and seals only if you give them your proof code, and never your "
          "own words. Legal aid sees a whole evidence file only if you give them its code. If you are in danger, a trained helper reads that conversation so they can help you. To write "
          "answers, your words are sent to an AI service, so please do not type passwords or ID numbers.",
    "bn": "আপনার খাতা, কথোপকথন আর কাগজ আপনার জন্য গোপনে রাখা হয়; অ্যাকাউন্ট থাকলে সেগুলো আপনার পিন দিয়ে সুরক্ষিত। "
          "কোনো ঋণদাতা বা কর্মসূচি শুধু তখনই আপনার মোট হিসাব আর সিল দেখতে পায়, যখন আপনি তাদের আপনার প্রমাণ কোড দেন, "
          "আর আপনার নিজের কথা কখনো দেখে না। আপনি কোড দিলে তবেই আইনি সহায়তা পুরো প্রমাণের ফাইল দেখে। বিপদে পড়লে একজন প্রশিক্ষিত সহায়তাকর্মী সেই কথোপকথন পড়েন, যাতে আপনাকে "
          "সাহায্য করতে পারেন। উত্তর লিখতে আপনার কথা একটি এআই সেবায় পাঠানো হয়, তাই পাসওয়ার্ড বা পরিচয়পত্রের নম্বর "
          "লিখবেন না।",
    "sw": "Daftari lako, mazungumzo na karatasi zako zinatunzwa kwa siri kwa ajili yako; ukiwa na akaunti zinalindwa "
          "na PIN yako. Mkopeshaji au programu huona jumla na mihuri yako tu ukiwapa msimbo wako wa uthibitisho, na "
          "kamwe hawaoni maneno yako mwenyewe. Msaada wa kisheria huona faili nzima ya ushahidi ukiwapa nambari yake tu. Ukiwa hatarini, msaidizi aliyefunzwa husoma mazungumzo hayo ili "
          "akusaidie. Ili kuandika majibu, maneno yako hutumwa kwa huduma ya AI, kwa hivyo tafadhali usiandike "
          "nywila au namba za kitambulisho.",
    "es": "Su libreta, sus conversaciones y sus papeles se guardan en privado para usted; con una cuenta, los "
          "protege su PIN. Un prestamista o un programa solo ve sus totales y sellos si usted le da su código de "
          "prueba, y nunca sus propias palabras. La ayuda legal ve un archivo de pruebas completo solo si usted le da su código. Si usted está en peligro, una persona capacitada lee esa "
          "conversación para poder ayudarle. Para escribir las respuestas, sus palabras se envían a un servicio de "
          "IA, así que no escriba contraseñas ni números de identificación.",
}


def _short(text: str, words: int) -> bool:
    return len(text.split()) <= words


def about_question(text: str) -> str | None:
    """'about', 'free' or 'private' when the message asks about HerEvo itself; otherwise None."""
    t = text.strip()
    if _PRIVATE.search(t) and _short(t, 14):
        return "private"
    if _FREE.search(t) and _short(t, 12):
        return "free"
    if _ABOUT.search(t) and _short(t, 12):
        return "about"
    return None


def answer(kind: str, lang: str) -> tuple[str, str]:
    table = {"about": ABOUT, "free": FREE, "private": PRIVATE}[kind]
    return table.get(lang, table["en"]), table["en"]
