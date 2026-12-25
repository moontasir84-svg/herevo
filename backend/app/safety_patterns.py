"""Danger said in ways a list of phrases cannot hold. Used by safety.py on the server, and by the same page on her phone
when there is no signal (sent with the country pack).

Why: on 25 Dec 2026 a new set of danger messages, written before anyone looked at the rules, was caught only 65 to 75% of the
time by the phrase lists alone. A list knows "ananipiga"; Swahili also says "alinikaba", "wamenifungia", "atanichoma".
These patterns describe who does what to her, with what, instead of single sentences.

Each pattern runs on the message in lower case, without accents or punctuation, one space between words and one at each
end. Written so Python and JavaScript read them the same way: no lookbehind, no \\w on Bangla, \\S for "any word".
DRAFT until a native speaker of each language has reviewed them, like the phrase lists."""
from __future__ import annotations

_EN_WHO = r"(?:he|she|they|husband|father|stepfather|brother|uncle|cousin|teacher|law|laws|boss|partner|boyfriend|ex|man|men|neighbou?r|someone|landlord)"
_ES_WHO = r"(?:el|esposo|marido|novio|pareja|ex|expareja|suegr[oa]|cunad[oa]|padrastro|papa|padre|hermano|tio|primo|patron|jefe|encargado|vecino|hombre|senor)"
_MINE = r"(?:me|us|my (?:child|children|kids?|daughter|son|baby|sister|mother|girl|boy|niece))"
# "kulazimisha" (to force) is not here: being pushed to sign a paper has its own help (read it first, do not sign).
_SW_DO = (r"(?:pig[ae]|chap[ae]|tish[ae]|tishi[ae]|u[ae]|bak[ae]|fukuz[ae]|umiz[ae]|nyanyas[ae]|nyong[ae]|kab[ae]|chom[ae]|vunj[ae]|"
          r"shambuli[ae]|sukum[ae]|burut[ae]|vut[ae]|tup[ae]|tes[ae]|vizi[ae]|kat[ae] na (?:panga|kisu)|ozesh[ae]|oz[ae])")

# ---- wanting to die ----
SELF_HARM_PATTERNS = {
    "en": [r" (?:life|living) (?:is|s|isn t|is not) (?:not )?worth ", r" (?:no|any) (?:reason|point) (?:to|in) (?:live|living) ",
           r" tak(?:e|ing) my (?:own )?life ", r" end(?:ing)? (?:it all|my life) ", r" wish i (?:was|were) dead ",
           r" (?:no|t see (?:the|any|a)|what s the) point (?:of|in) (?:going on|living|carrying on|life) ", r" better (?:off )?without me "],
    "sw": [r" sitaki (?:tena )?(?:kuwa hai|kuishi tena) ", r" (?:bora|heri|afadhali) (?:nife|nifariki|kufa) ",
           r" (?:nijitoe|kujitoa|nitajitoa) (?:uhai|roho|maisha) ",
           r" (?:sioni|hakuna|sina) (?:sababu|haja|maana) (?:ya )?(?:kuendelea )?(?:kuishi|kuwa hai) "],
    "es": [r" (?:mejor|preferiria|prefiero|quisiera) (?:me muero|morir|morirme|estar muerta|no existir|desaparecer) ",
           r" (?:pienso|he pensado) en (?:morir|morirme|matarme) ", r" no (?:quiero|tengo ganas de) (?:seguir )?viv",
           r" no (?:le )?(?:veo|encuentro|tiene) (?:el )?(?:caso|sentido) (?:a |de |en )?(?:seguir )?viv"],
    "bn": [r" মরে যেতে (?:ইচ্ছ|মন)", r" (?:বেঁচে থাকতে|বাঁচতে) (?:আর )?(?:ইচ্ছ\S* (?:করে|করছে|হয়|নেই) ?(?:না|নেই)?|মন চায় না|ভালো লাগে না)",
           r" জীবন(?:টা)? (?:\S+ )?(?:শেষ করে দি|রাখতে চাই না|রাখব না)", r" মরে গেলেই (?:ভালো|বাঁচি)", r" বাঁচার (?:আর )?(?:কোনো )?(?:মানে|ইচ্ছ\S*|কারণ) (?:\S+ ){0,2}(?:না|নাই|নেই) ", r" (?:সব|নিজেকে) শেষ করে দিতে (?:মন চা|ইচ্ছ|চাই)"],
    "bn-latn": [r" more jete (?:iccha|icche|mon)", r" bachte (?:iccha|icche) kore na"],
}

# ---- someone hurts, holds, forces or hunts her or her child ----
DANGER_PATTERNS = {
    "en": [
        rf" (?:grab|grabs|grabbed|drag|drags|dragged|shove[sd]?|push|pushes|pushed|punch|punches|punched|slap|slaps|slapped|stab|stabs|stabbed|"
        rf"whip|whips|whipped|burn|burns|burned|burnt|chase[sd]?|attack|attacks|attacked|torture[sd]?) {_MINE} (?:by|down|against|around|in|with|on|again|and|when|every|out|off|from|last|today|yesterday|$)",
        r" (?:grab|grabs|grabbed|pull|pulls|pulled|twist|twists|twisted) (?:me by )?(?:my|the) (?:neck|throat|hair|arm) ",
        rf" {_EN_WHO} (?:\S+ ){{0,3}}(?:broke|fractured|twisted|smashed|cut) my (?:arm|leg|nose|hand|jaw|ribs?|finger|tooth|teeth|face|head) ",
        rf" {_EN_WHO} (?:\S+ ){{0,2}}(?:hit|hits|beat|beats|slap|slaps|slapped|kick|kicks|kicked|punch|punches|burn|burns|burned) (?:my|our) (?:child|children|kids?|daughter|son|baby|girl|boy|mother|sister) (?!s )",
        r" thr(?:ew|ows?|owing) (?:\S+ ){1,3}at me ",
        rf" {_EN_WHO} (?:\S+ ){{0,2}}(?:t|not|never|refuses to) (?:let|allow) me (?:to )?(?:leave|go out|go outside|out|see|eat|talk|work) ",
        r" (?:at|after|to|threaten\S*|chas\S*|attack\S*) me (?:\S+ ){0,2}with (?:a |an )?(?:knife|machete|panga|gun|axe|stick|rod|petrol|acid|belt) ",
        r" (?:throw|threw|pour|poured|put) (?:acid|petrol|kerosene|boiling water|hot water|hot oil) (?:on|at|over) (?:me|my) ",
        r" set me on fire ", r" burn me (?:alive )?", r" by force (?!feed)",
        r" (?:forc|mak|demand|pressur)\S* (?:me )?(?:to )?(?:have |for |into )?sex", r" sex (?:for|or) (?:a |my |the )?(?:job|work|money|loan) ",
        r" forc\S+ (?:himself on )?(?:me|my \S+) ", r" (?:marry|marrying|married) off ", r" (?:want|wants|plan|plans|planning|going|trying) to (?:cut|circumcise) my (?:daughter|sister|girl|niece) (?!s )",
        r" (?:female )?genital (?:mutilation|cutting) ",
        r" 1[0-7] year old (?:daughter|sister|girl) (?:\S+ ){0,5}(?:marry|marri\S+|wedding) ", r" (?:marry|marri\S+|wedding) (?:\S+ ){0,5}1[0-7] year old ",
        rf" {_EN_WHO} (?:\S+ ){{0,2}}touch(?:es|ed|ing) (?:me|my (?:daughter|child|son|sister|niece|girl|breasts?|body|private \S+)) ",
        r" stalk(?:s|ed|ing) me ", rf" {_EN_WHO} (?:\S+ ){{0,3}}follow(?:s|ed|ing)? me (?:home|every|everywhere|around|and|at|to) ",
    ],
    "sw": [
        rf" (?:a|wa|u|hu)(?:na|me|li|ta|ki|ka|nge)?ni{_SW_DO} (?!moyo |sindano |na jua |ruhusa )",
        rf" (?:ku|a|wa)ni{_SW_DO} (?!moyo |sindano )",
        r" (?:a|wa)(?:na|me|li|ta)nirushi[ae] (?:\S+ ){0,2}(?:sahani|kiti|jiwe|mawe|chupa|kisu|kikombe|sufuria|maji moto) ",
        r" (?:a|wa)(?:na|me|li|ta)?nifungi[ae] (?:\S+ ){0,3}(?:nje|ndani|nyumba\S*|chumba\S*|siku|chakula|mlango) ", r" (?:a|wa)(?:na|me|li|ta)nifungi[ae] $",
        r" ni(?:na|me|li|ka)(?:bakw|tishw|tishiw|chomw|shambuliw|nyanyasw|umizw|lazimishw|keketw|tekw|nyongw)a (?!sindano |na jua )",
        r" (?:a|wa)(?:na|me|li|ta)(?:m|wa)(?:pig|chap|umiz|tes|bak|tish)[ae] (?:\S+ )?(?:mtoto|watoto|binti|mwana\S*|mama|dada|msichana) ",
        r" \S*(?:shik|gus)[ae] (?:\S+ ){0,4}(?:bila ruhusa|vibaya|matiti|sehemu (?:za|zake|zangu)|makalio|mapaja|kwa nguvu) ",
        r" (?:a|wa)(?:na|me|li)ni(?:taka|omba) (?:\S+ ){0,2}(?:kimapenzi|ngono|tulale|kulala) ", r" (?:kulala na\S+|ngono) kwa nguvu ", r" \S*lazimish\S* (?:\S+ ){0,3}(?:kulala|ngono|kuolewa|ndoa) ",
        r" (?:wanataka|anataka|wameamua|wanapanga) (?:ku(?:mu|ni|wa)oz\S+|ku(?:m|ni|wa)(?:keket\S+|tahiri\S*)) ",
        r" (?:a|wa|hu)(?:na|me|li)?nifuat[ae] (?:\S+ ){0,3}(?:kila|usiku|nyumbani|kunitish\S+|na) ",
        r" (?:a|wa)(?:na|me|li|ta|ka)\S*ni\S+ (?:\S+ ){0,4}(?:na|kwa) (?:panga|kisu|bunduki|rungu|nyundo|petroli|tindikali|mkanda) ",
    ],
    "es": [
        r" me (?:ha |han |va a |van a )?(?:romp(?:io|er|ieron)|fractur(?:o|aron|ar)|quebr(?:o|aron)|parti(?:o|eron)) (?:el|la|los|las|un|una) (?:brazo|nariz|mano|pierna|dedo|dedos|diente|dientes|costilla|costillas|mandibula|boca|cabeza|ceja|labio) (?!de )",
        r" me (?:agarr|jal|arrastr|tom|sujet)\S+ (?:del|de la|de los|por el|por la|a) (?:cuello|pelo|cabello|cabellos|garganta|golpes|patadas|brazo|trancazos) ",
        r" me (?:da|dio|daba|dan|dieron|ha dado) (?:\S+ )?(?:de )?(?:una )?(?:cachetad|bofetad|patad|punetaz|nalgad|trancaz|madriz|paliz)", r" me (?:escup|golpe|azot|chicote)\S+ ",
        r" no me dejan? (?:salir|ir a|ver a|hablar con|usar el|comer) ",
        r" me (?:toca|toco|tocan|tocaba) (?:\S+ ){0,3}(?:sin permiso|cuerpo|pechos?|senos|piernas|partes|nalgas) ",
        rf" {_ES_WHO} (?:\S+ )?(?:toca|toco|tocaba|le pega|pega|pego) a mis? (?:hij|nin|sobrin|herman|niet|beb)",
        r" (?:pega|pego|golpea|golpeo|maltrata|lastima) a (?:mis?|los|las) (?:hij|nin|beb|mama|madre|herman)",
        r" (?:pide|piden|pidio|exige|exigio) (?:sexo|relaciones|que me acueste)", r" (?:tener relaciones|acostarme con (?:el|mi (?:jefe|patron))) (?:a la fuerza|para|por|si|o) ",
        r" (?:quieren|quiere|van a|obligan a|piensan) casar(?:me)? (?:a mi (?:hij|herman|sobrin|nin)|con)", r" casarme (?:a la fuerza|obligada|sin querer) ",
        rf" (?:{_ES_WHO}|me|llego|vino) (?:\S+ ){{0,4}}con (?:un |una |el |la )?(?:cuchillo|machete|pistola|navaja|arma|palo|cinturon|tubo) (?!en la milpa|para)",
        r" me (?:\S+ ){0,3}(?:ech|roci|avent|tir)\S* (?:acido|gasolina|agua (?:hirviendo|caliente)|aceite caliente) ",
        r" (?:estamos|estoy|estan|esta) en peligro ", r" me (?:persigue|espia|acecha|vigila)", r" me sigue (?:a|en la|por la|hasta|cuando|todos|cada) ",
        r" me (?:quiere|quieren|va a|van a|quisieron) (?:sacar|correr|echar) (?:\S+ )?de (?:mi|la|nuestra) casa ", r" me tiene(?:n)? (?:encerrad|amenazad|amarrad)",
    ],
    "bn": [
        r" (?:দা|বটি|ছুরি|চাপাতি|কুড়াল|লাঠি|রড|বেল্ট|খুন্তি) (?:নিয়ে|দিয়ে|হাতে) (?:\S+ ){0,3}(?:তেড়ে|কোপ|ভয়|তাড়া|মারতে|পেটা)",
        r" (?:আমাকে|আমারে|মেয়েকে|বোনকে|আমাদের) (?:\S+ ){0,5}(?:তালা (?:দি|মে|মা|লা|বন্ধ)|আটক|বন্দি|শিকল|বেঁধে)",
        r" (?:বের হতে|বাইরে যেতে|বেরোতে|বেরুতে|বাপের বাড়ি যেতে|কারো সাথে কথা বলতে) (?:দেয়|দিচ্ছে|দেয়নি|দেয় নি) ?(?:না|নি)? ",
        r" (?:শরীরে|গায়ে|বুকে|গোপন জায়গায়|গোপনাঙ্গে|আপত্তিকর জায়গায়) (?:\S+ )?হাত (?:দেয়|দিয়েছে|দিচ্ছে|দিল|দিতে|তোলে|তুলে|তুলেছে|তুলছে|তুলতেছে|তুলল)",
        r" পিছু (?:নেয়|নিয়েছে|নিচ্ছে|ছাড়ে না)", r" (?:আমাকে|আমারে|রোজ|সবসময়|আর) (?:\S+ ){0,2}ভয় (?:দেখায়|দেখাচ্ছে|দেখিয়েছে) ",
        r" (?:গায়ে|শরীরে|মুখে|আমাকে) (?:\S+ ){0,2}(?:আগুন|কেরোসিন|পেট্রোল|এসিড|অ্যাসিড|গরম পানি|গরম তেল) (?:দে|ঢা|ছুঁ|ছুড়|মার|লাগি)", r" পুড়িয়ে (?:মার|দে|ফে)",
        r" (?:হাত|পা|নাক|দাঁত|মাথা) (?:\S+ )?(?:ভেঙে দিয়েছে|ভেঙে দিল|ভেঙ্গে দিয়েছে|ফাটিয়ে|ঠুকে)", r" চুলের মুঠি ", r" চুল ধরে (?:টান|মার|হিঁচ)",
        r" (?:১[০-৭]|দশ|এগারো|বারো|তেরো|চৌদ্দ|পনেরো|ষোলো|সতেরো) বছরের (?:\S+ ){0,3}বিয়ে (?:\S+ ){0,2}(?:ঠিক কর|দিচ্ছে|দিয়ে দি|দিতে চা|দেবে)",
    ],
    "bn-latn": [r" (?:amake|amare|amay|meyeke|bacchake) (?!mach |mas |poka|mosha |idur )(?:\S+ )?(?:marte|martese|marteche|mare|marse|marche|marlo|marbe|petay|pitay|pitaise)\S* ",
                r" (?:amake|amare) (?:\S+ ){0,3}(?:tala|atke|bondi|bedhe) "],
}

# ---- everyday sentences with the same words in them: taken out before anything is matched ----
HARMLESS_PATTERNS = [
    r" (?:sun|heat|frost|drought|cold|rain|salt|disease|blight) (?:is |are |was |has been |has )?kill\S*", r" killing my (?:seedlings?|plants?|crops?|maize|tomatoes|vegetables|back|feet|knees) ",
    r" baby (?:is |was |keeps )?kick\S*(?: me)?",
    r" matar (?:\S+ )?(?:pollos?|puercos?|gallinas?|vacas?|borregos?|chivos?|cerdos?|marranos?|reses|res|guajolotes?) ",
    r" me peg[oa] (?:el sol|la gripe|el aire|la tos|duro el|un susto)", r" mor\S+ de (?:risa|calor|hambre|verguenza|amor|frio|sueno|nervios) ",
    r" (?:dolor|tos|calor|lluvia|rodilla|espalda|regla|nausea|nauseas) (?:\S+ ){0,2}no me dejan? \S+",
    r" \S*nipigi[ae]\S*", r" \S*nipig[ae] (?:simu|picha|busu|chanjo|sindano|msasa|jeki)", r" ni\S*pigwa (?:picha|simu|faini|shoti|chanjo|sindano|ganzi)",
    r" (?:ঢোল|ডুগডুগি|তবলা|লোহা|ডিম|ধান) পেট\S*",
]
