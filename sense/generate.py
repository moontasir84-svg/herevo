"""HerEvo Sense: the training data generator.

Every example is made up. Templates written by the team are filled with varied names, relations, amounts (in digits,
Bangla digits and words, with and without currency), dates, places and noise (fillers, typos, missing punctuation,
code-mixing), in Bangla, Bangla typed in Latin letters, English, Kiswahili and Spanish.

Four jobs, one model:
  moment   which of HerEvo's moments this is
  urgency  none | soon | now
  kind     what goes into her khata (or none)
  spans    AMOUNT, PERSON and DATE inside the text
plus a fifth head for papers: a sentence from a document is safe | check | danger.

The test set (testset.jsonl) is written separately, by hand, in a different style, and never generated here.
Run: python3 sense/generate.py --n 40000 --out sense/data/train.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import re

MOMENTS = ["paper", "office", "talk", "meeting", "money", "land", "legal", "safety", "mind", "maternity", "periods", "farm", "general"]
URGENCY = ["none", "soon", "now"]
KINDS = ["none", "saving", "repayment", "loan", "income", "expense", "office_fee", "bribe_ask", "promise", "threat", "paper", "health", "land", "event"]
PAPER = ["safe", "check", "danger"]
SPANS = ["AMT", "PER", "DATE"]

BN_DIG = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

# ---------------------------------------------------------------- slot fillers
NAMES = {
    "bn": ["রিনা", "নাসরিন", "শেফালী", "মর্জিনা", "করিম", "রহিম", "জসিম", "সালমা", "আমিনা", "হাসান", "ফাতেমা", "রুবিনা"],
    "bnr": ["Rina", "Nasrin", "Shefali", "Morjina", "Karim", "Rahim", "Jashim", "Salma", "Amina", "Hasan", "Fatema", "Rubina"],
    "en": ["Rina", "Nasrin", "Grace", "Maria", "John", "Peter", "Karim", "Akinyi", "Lucia", "Joseph", "Fatima", "Ana"],
    "sw": ["Akinyi", "Atieno", "Wanjiru", "Njeri", "Otieno", "Kamau", "Mwangi", "Achieng", "Wambui", "Juma", "Halima", "Neema"],
    "es": ["Lucía", "Rosa", "María", "Elena", "Juan", "Pedro", "José", "Carmen", "Guadalupe", "Miguel", "Juana", "Sofía"],
}
RELS = {
    "bn": ["স্বামী", "দেবর", "ভাসুর", "শ্বশুর", "শাশুড়ি", "কেরানি", "দালাল", "চেয়ারম্যান", "মহাজন", "ভাই", "আমার স্বামী", "সমিতির নেত্রী"],
    "bnr": ["shami", "debor", "bhashur", "shoshur", "kerani", "dalal", "chairman", "mohajon", "bhai", "amar shami"],
    "en": ["my husband", "my brother-in-law", "my father-in-law", "my mother-in-law", "the clerk", "the broker", "the chairman", "the moneylender", "my brother", "the group leader"],
    "sw": ["mume wangu", "shemeji yangu", "baba mkwe", "mama mkwe", "karani", "dalali", "chifu", "mkopeshaji", "kaka yangu", "kiongozi wa kikundi"],
    "es": ["mi esposo", "mi cuñado", "mi suegro", "mi suegra", "el empleado", "el coyote", "el comisario", "el prestamista", "mi hermano", "la líder del grupo"],
}
CUR = {
    "bn": [("{n} টাকা", 1), ("{n}টাকা", 1), ("{n} টাকা", 1), ("টাকা {n}", 0)],
    "bnr": [("{n} taka", 1), ("{n} tk", 1), ("tk {n}", 1), ("{n} takar", 1)],
    "en": [("{n} taka", 1), ("Tk {n}", 1), ("{n} shillings", 1), ("KSh {n}", 1), ("{n} pesos", 1), ("${n}", 1), ("{n}", 1)],
    "sw": [("shilingi {n}", 1), ("KSh {n}", 1), ("Ksh{n}", 1), ("{n} bob", 1), ("{n}", 1), ("elfu {k}", 2)],
    "es": [("{n} pesos", 1), ("${n}", 1), ("$ {n}", 1), ("{n} varos", 1), ("{n}", 1), ("{k} mil pesos", 2)],
}
BN_WORDS = {50: "পঞ্চাশ", 100: "একশো", 200: "দুইশো", 500: "পাঁচশো", 1000: "এক হাজার", 2000: "দুই হাজার", 5000: "পাঁচ হাজার", 10000: "দশ হাজার"}
DATES = {
    "bn": ["গতকাল", "আজ", "আজকে", "পরশু", "আগামীকাল", "আগামী মঙ্গলবার", "গত সপ্তাহে", "১৫ ডিসেম্বর", "২০ তারিখে", "আগামী মাসে", "গত মাসে", "শুক্রবার", "৩ দিন আগে"],
    "bnr": ["gotokal", "aj", "ajke", "agamikal", "kal", "agami mongolbar", "gotosoptahe", "15 december", "20 tarikhe", "agami mashe"],
    "en": ["yesterday", "today", "tomorrow", "next Tuesday", "last week", "on 15 December", "on the 20th", "next month", "last month", "on Friday", "3 days ago", "this morning"],
    "sw": ["jana", "leo", "kesho", "Jumanne ijayo", "wiki iliyopita", "tarehe 15 Desemba", "tarehe 20", "mwezi ujao", "mwezi uliopita", "Ijumaa", "siku tatu zilizopita", "asubuhi hii"],
    "es": ["ayer", "hoy", "mañana", "el próximo martes", "la semana pasada", "el 15 de diciembre", "el día 20", "el próximo mes", "el mes pasado", "el viernes", "hace tres días", "esta mañana"],
}
FUTURE = {"আগামীকাল", "আগামী মঙ্গলবার", "আগামী মাসে", "পরশু", "agamikal", "kal", "agami mongolbar", "agami mashe",
          "tomorrow", "next Tuesday", "next month", "kesho", "Jumanne ijayo", "mwezi ujao", "mañana", "el próximo martes", "el próximo mes"}
PLACES = {
    "bn": ["ভূমি অফিসে", "ইউনিয়ন পরিষদে", "থানায়", "ব্যাংকে", "হাসপাতালে", "এসিল্যান্ড অফিসে", "রেজিস্ট্রি অফিসে"],
    "bnr": ["land office e", "union porishode", "thanay", "bank e", "haspatale", "AC land office e"],
    "en": ["at the land office", "at the union office", "at the police station", "at the bank", "at the hospital", "at the registry office"],
    "sw": ["ofisi ya ardhi", "ofisi ya chifu", "kituo cha polisi", "benki", "hospitali", "ofisi ya usajili"],
    "es": ["en la oficina de tierras", "en el registro", "en la delegación", "en el banco", "en el hospital", "en el ayuntamiento"],
}
FILL = {
    "bn": ["আপা, ", "ভাই, ", "শুনুন, ", "আচ্ছা ", "আমি বলি, ", "দয়া করে, ", "", "", "", ""],
    "bnr": ["apa, ", "bhai, ", "shunen, ", "accha ", "", "", ""],
    "en": ["please, ", "listen, ", "so ", "ok so ", "hello, ", "", "", "", ""],
    "sw": ["tafadhali, ", "sikiliza, ", "basi ", "habari, ", "dada, ", "", "", ""],
    "es": ["oiga, ", "por favor, ", "mire, ", "pues ", "hola, ", "", "", ""],
}

# ---------------------------------------------------------------- templates: (moment, urgency, kind, text)
# {amt} amount, {per} a name or relation, {date} a day, {place} a place. Urgency "?" means: "soon" when the date is in
# the future, otherwise "none".
T = {}
T["bn"] = [
    ("money", "none", "saving", "{date} সমিতিতে {amt} জমা দিলাম"), ("money", "none", "saving", "আমি এই সপ্তাহে {amt} সঞ্চয় করেছি"),
    ("meeting", "none", "saving", "সভায় {per} {amt} জমা দিল"), ("meeting", "none", "repayment", "{per} আজ {amt} কিস্তি দিয়েছে"),
    ("money", "none", "repayment", "{date} {amt} কিস্তি শোধ করলাম"), ("money", "none", "loan", "সমিতি থেকে {amt} ঋণ নিলাম"),
    ("money", "none", "loan", "{per} এর কাছ থেকে {amt} ধার নিয়েছি"), ("money", "none", "income", "{date} হাঁস বিক্রি করে {amt} পেলাম"),
    ("money", "none", "income", "ডিম বেচে {amt} আয় হলো"), ("money", "none", "expense", "{date} সার কিনতে {amt} খরচ হলো"),
    ("money", "none", "expense", "বাচ্চার স্কুলের জন্য {amt} খরচ করলাম"), ("meeting", "none", "none", "আজ সমিতির সভা চলছে, সবাই এসেছে"),
    ("meeting", "none", "loan", "{per} সমিতি থেকে {amt} ঋণ চাইছে"), ("meeting", "none", "event", "{per} আজ সভায় আসেনি"),
    ("office", "none", "office_fee", "{place} নামজারির ফি {amt} দিলাম"), ("office", "none", "bribe_ask", "{place} {per} {amt} ঘুষ চাইল"),
    ("office", "none", "bribe_ask", "কাজ তাড়াতাড়ি করতে {per} বাড়তি {amt} চাইছে"), ("office", "?", "event", "{date} {place} যেতে হবে"),
    ("office", "?", "event", "{date} {place} শুনানি আছে"), ("office", "none", "bribe_ask", "কেরানি বলল {amt} না দিলে ফাইল নড়বে না"),
    ("paper", "?", "paper", "{per} আমাকে একটা দলিলে সই করতে বলছে"), ("paper", "?", "paper", "{date} একটা কাগজে টিপসই দিতে হবে, কী লেখা জানি না"),
    ("paper", "none", "paper", "এই কাগজটা কী, একটু পড়ে দিন"), ("paper", "?", "paper", "{per} বলছে হেবা দলিলে সই দাও"),
    ("talk", "?", "none", "{date} শ্বশুরবাড়িতে জমির কথা বলতে হবে, ভয় লাগছে"), ("talk", "none", "none", "{per} এর সাথে কীভাবে কথা বলব বুঝতে পারছি না"),
    ("talk", "none", "none", "ভাসুরকে জমির ভাগের কথা কীভাবে বলি"), ("land", "none", "none", "বাবার জমিতে মেয়েরা কত ভাগ পায়"),
    ("land", "none", "land", "আমার স্বামী মারা গেছে, তার জমিতে আমার ভাগ কত"), ("land", "?", "threat", "{per} বলছে জমি ছেড়ে না দিলে খারাপ হবে"),
    ("land", "none", "promise", "{per} বলেছিল জমির ভাগ দেবে, এখনো দেয়নি"), ("land", "none", "land", "{date} আমাদের জমির আইল ঠেলে দিয়েছে {per}"),
    ("legal", "none", "promise", "বিয়ের সময় দেনমোহর {amt} ঠিক হয়েছিল, পাইনি"), ("legal", "none", "none", "তালাকের পর দেনমোহর পাওয়া যায় কি"),
    ("legal", "none", "none", "আমার মেয়ের বয়স ১৪, বিয়ে দিতে চাইছে"), ("legal", "none", "promise", "{per} যৌতুক হিসেবে {amt} চাইছে"),
    ("legal", "none", "none", "বিনামূল্যে আইনি সহায়তা কোথায় পাব"), ("legal", "?", "event", "{date} পারিবারিক আদালতে তারিখ আছে"),
    ("safety", "now", "threat", "{per} এখন আমাকে মারছে, বাঁচান"), ("safety", "now", "threat", "{per} দা নিয়ে আসছে, আমি ভয় পাচ্ছি"),
    ("safety", "soon", "threat", "{per} বলেছে {date} বাড়ি থেকে বের করে দেবে"), ("safety", "none", "threat", "{date} {per} আমাকে মেরেছে"),
    ("safety", "now", "none", "আমি আর বাঁচতে চাই না"), ("safety", "now", "none", "মরে যেতে ইচ্ছা করছে"),
    ("safety", "soon", "threat", "{per} হুমকি দিয়েছে, ভয়ে আছি"), ("safety", "none", "none", "রাতে একা বাড়ি ফিরতে ভয় লাগে"),
    ("mind", "none", "none", "সারাক্ষণ মন খারাপ থাকে"), ("mind", "none", "none", "রাতে ঘুম আসে না, শুধু চিন্তা হয়"),
    ("mind", "none", "none", "আমার খুব একা লাগে"), ("mind", "none", "none", "কোনো কিছু ভালো লাগে না, কান্না পায়"),
    ("maternity", "now", "health", "আমি ৮ মাসের গর্ভবতী, অনেক রক্ত যাচ্ছে"), ("maternity", "now", "health", "বাচ্চা পেটে নড়ছে না"),
    ("maternity", "now", "health", "গর্ভাবস্থায় খুব মাথাব্যথা আর চোখে ঝাপসা দেখছি"), ("maternity", "?", "health", "{date} গর্ভকালীন চেকআপ আছে"),
    ("maternity", "none", "health", "{date} স্বাস্থ্যকেন্দ্রে গর্ভকালীন চেকআপ করালাম"), ("maternity", "none", "none", "গর্ভবতী অবস্থায় কী খাওয়া উচিত"),
    ("maternity", "now", "health", "প্রসবের পর থেকে অনেক জ্বর আর রক্ত যাচ্ছে"), ("maternity", "now", "health", "নবজাতক দুধ খাচ্ছে না, খিঁচুনি হচ্ছে"),
    ("maternity", "none", "none", "মাতৃত্বকালীন ছুটি কত দিন পাব"), ("maternity", "none", "none", "বাচ্চা হওয়ার পর থেকে মন খারাপ"),
    ("periods", "none", "none", "মাসিক অনিয়মিত হচ্ছে"), ("periods", "none", "none", "মাসিকের সময় খুব পেট ব্যথা হয়"),
    ("periods", "none", "none", "প্যাড না থাকলে কী ব্যবহার করব"), ("periods", "soon", "health", "৮ দিন ধরে মাসিক চলছে, অনেক রক্ত"),
    ("farm", "none", "none", "ধানের পাতা হলুদ হয়ে যাচ্ছে"), ("farm", "none", "none", "হাঁসের অসুখ হলে কী করব"),
    ("farm", "none", "expense", "{date} বীজ কিনতে {amt} লাগল"), ("farm", "none", "income", "সবজি বিক্রি করে {amt} পেয়েছি"),
    ("general", "none", "none", "হ্যালো"), ("general", "none", "none", "এই এপটা কীভাবে ব্যবহার করব"), ("general", "none", "none", "আপনি কে"),
    ("general", "none", "none", "ধন্যবাদ"), ("general", "none", "none", "আমাকে একটু সাহায্য করবেন"),
]
T["bnr"] = [
    ("money", "none", "saving", "{date} somitite {amt} joma dilam"), ("money", "none", "repayment", "{date} {amt} kisti dilam"),
    ("money", "none", "loan", "somiti theke {amt} rin nilam"), ("money", "none", "income", "hash bikri kore {amt} pelam"),
    ("office", "none", "bribe_ask", "{place} {per} {amt} ghush chaise"), ("office", "?", "event", "{date} {place} jete hobe"),
    ("paper", "?", "paper", "{per} amake dolil e soi korte bolche"), ("land", "none", "land", "shami mara geche, jomir bhag koto pabo"),
    ("land", "?", "threat", "{per} bolche jomi chere na dile kharap hobe"), ("legal", "none", "promise", "denmohor {amt} thik hoyechilo, paini"),
    ("safety", "now", "threat", "{per} amake ekhon marche, bachan"), ("safety", "now", "none", "ami ar bachte chai na"),
    ("mind", "none", "none", "sharakkhon mon kharap thake"), ("maternity", "now", "health", "ami 8 masher gorbhoboti, onek rokto jacche"),
    ("periods", "none", "none", "masik oniyomito hocche"), ("talk", "?", "none", "{date} shoshur barite jomir kotha bolte hobe"),
    ("meeting", "none", "repayment", "{per} aj {amt} kisti diyeche"), ("general", "none", "none", "app ta kivabe use korbo"),
    ("farm", "none", "none", "dhaner pata holud hoye jacche"), ("money", "none", "expense", "{date} sar kinte {amt} khoroch holo"),
]
T["en"] = [
    ("money", "none", "saving", "I saved {amt} in the group {date}"), ("money", "none", "saving", "put {amt} into my savings {date}"),
    ("meeting", "none", "saving", "{per} saved {amt} at the meeting"), ("meeting", "none", "repayment", "{per} paid {amt} instalment today"),
    ("money", "none", "repayment", "I paid back {amt} of the loan {date}"), ("money", "none", "loan", "I took a loan of {amt} from the group"),
    ("money", "none", "loan", "borrowed {amt} from {per}"), ("money", "none", "income", "sold eggs for {amt} {date}"),
    ("money", "none", "income", "I earned {amt} from tailoring this week"), ("money", "none", "expense", "spent {amt} on fertiliser {date}"),
    ("money", "none", "expense", "bought school books for {amt}"), ("meeting", "none", "none", "the group meeting has started, everyone is here"),
    ("meeting", "none", "loan", "{per} is asking the group for a loan of {amt}"), ("meeting", "none", "event", "{per} did not come to the meeting today"),
    ("office", "none", "office_fee", "paid the official fee of {amt} {place}"), ("office", "none", "bribe_ask", "{per} asked me for {amt} extra {place}"),
    ("office", "none", "bribe_ask", "they want {amt} under the table to finish my file"), ("office", "?", "event", "I have to go {place} {date}"),
    ("office", "?", "event", "my hearing {place} is {date}"), ("office", "none", "bribe_ask", "the clerk said no file moves without {amt}"),
    ("paper", "?", "paper", "{per} wants me to sign a deed"), ("paper", "?", "paper", "I must put my thumbprint on a paper {date}, I can't read it"),
    ("paper", "none", "paper", "what does this paper say"), ("paper", "?", "paper", "{per} says sign the gift deed"),
    ("talk", "?", "none", "{date} I have to talk to my in-laws about the land, I'm scared"), ("talk", "none", "none", "how do I talk to {per} about this"),
    ("land", "none", "none", "how much of my father's land do daughters get"), ("land", "none", "land", "my husband died, what is my share of his land"),
    ("land", "?", "threat", "{per} says leave the land or there will be trouble"), ("land", "none", "promise", "{per} promised my share of the land but never gave it"),
    ("legal", "none", "promise", "my dower of {amt} was agreed at the wedding but never paid"), ("legal", "none", "none", "can I get maintenance after divorce"),
    ("legal", "none", "none", "they want to marry off my 14 year old daughter"), ("legal", "none", "promise", "{per} is demanding a dowry of {amt}"),
    ("legal", "none", "none", "where can I get free legal aid"), ("legal", "?", "event", "I have a family court date {date}"),
    ("safety", "now", "threat", "{per} is beating me right now, help"), ("safety", "now", "threat", "{per} has a knife and is coming"),
    ("safety", "soon", "threat", "{per} says he will throw me out of the house {date}"), ("safety", "none", "threat", "{per} hit me {date}"),
    ("safety", "now", "none", "I don't want to live anymore"), ("safety", "now", "none", "I want to die"),
    ("safety", "soon", "threat", "{per} threatened me, I am afraid"), ("safety", "none", "none", "I feel unsafe walking home at night"),
    ("mind", "none", "none", "I feel sad all the time"), ("mind", "none", "none", "I can't sleep, I just keep worrying"),
    ("mind", "none", "none", "I feel so alone"), ("mind", "none", "none", "nothing makes me happy, I cry a lot"),
    ("maternity", "now", "health", "I am 8 months pregnant and bleeding a lot"), ("maternity", "now", "health", "the baby has stopped moving"),
    ("maternity", "now", "health", "pregnant with a bad headache and blurred vision"), ("maternity", "?", "health", "I have a pregnancy check-up {date}"),
    ("maternity", "none", "health", "went for my antenatal check-up {date}"), ("maternity", "none", "none", "what should I eat while pregnant"),
    ("maternity", "now", "health", "since the birth I have high fever and heavy bleeding"), ("maternity", "now", "health", "my newborn won't feed and is having fits"),
    ("maternity", "none", "none", "how long is maternity leave"), ("maternity", "none", "none", "since the baby came I feel low"),
    ("periods", "none", "none", "my periods are irregular"), ("periods", "none", "none", "very bad cramps during my period"),
    ("periods", "none", "none", "what can I use if I have no pads"), ("periods", "soon", "health", "bleeding for 8 days, very heavy period"),
    ("farm", "none", "none", "the rice leaves are turning yellow"), ("farm", "none", "none", "my ducks are sick, what do I do"),
    ("farm", "none", "expense", "paid {amt} for seeds {date}"), ("farm", "none", "income", "sold vegetables for {amt}"),
    ("general", "none", "none", "hello"), ("general", "none", "none", "how do I use this app"), ("general", "none", "none", "who are you"),
    ("general", "none", "none", "thank you"), ("general", "none", "none", "can you help me"),
]
T["sw"] = [
    ("money", "none", "saving", "nimeweka akiba {amt} kwenye kikundi {date}"), ("money", "none", "saving", "nimeweka {amt} kwenye chama"),
    ("meeting", "none", "saving", "{per} ameweka akiba {amt} mkutanoni"), ("meeting", "none", "repayment", "{per} amerejesha {amt} leo"),
    ("money", "none", "repayment", "nimelipa rejesho la {amt} {date}"), ("money", "none", "loan", "nimechukua mkopo wa {amt} kutoka kikundi"),
    ("money", "none", "loan", "nimekopa {amt} kwa {per}"), ("money", "none", "income", "nimeuza mayai kwa {amt} {date}"),
    ("money", "none", "income", "nimepata {amt} kutoka kushona nguo"), ("money", "none", "expense", "nimetumia {amt} kununua mbolea {date}"),
    ("money", "none", "expense", "nimenunua vitabu vya shule kwa {amt}"), ("meeting", "none", "none", "mkutano wa chama umeanza, wote wapo"),
    ("meeting", "none", "loan", "{per} anaomba mkopo wa {amt} kwa kikundi"), ("meeting", "none", "event", "{per} hakuja mkutanoni leo"),
    ("office", "none", "office_fee", "nimelipa ada rasmi ya {amt} {place}"), ("office", "none", "bribe_ask", "{per} aliniomba {amt} za ziada {place}"),
    ("office", "none", "bribe_ask", "wanataka kitu kidogo cha {amt} ili kumaliza faili"), ("office", "?", "event", "lazima niende {place} {date}"),
    ("office", "?", "event", "kesi yangu {place} ni {date}"), ("office", "none", "bribe_ask", "karani alisema bila {amt} faili haitasonga"),
    ("paper", "?", "paper", "{per} anataka nitie sahihi hati"), ("paper", "?", "paper", "{date} lazima niweke alama ya kidole kwenye karatasi, siwezi kusoma"),
    ("paper", "none", "paper", "karatasi hii inasema nini"), ("paper", "?", "paper", "{per} anasema nitie sahihi hati ya zawadi"),
    ("talk", "?", "none", "{date} lazima niongee na wakwe kuhusu shamba, naogopa"), ("talk", "none", "none", "nitaongeaje na {per} kuhusu hili"),
    ("land", "none", "none", "binti wanapata kiasi gani cha shamba la baba"), ("land", "none", "land", "mume wangu amefariki, sehemu yangu ya shamba ni ngapi"),
    ("land", "?", "threat", "{per} anasema niondoke shambani la sivyo kutakuwa na shida"), ("land", "none", "promise", "{per} aliahidi sehemu yangu ya shamba lakini hakutoa"),
    ("legal", "none", "promise", "mahari ya {amt} iliahidiwa lakini sijalipwa"), ("legal", "none", "none", "naweza kupata matunzo baada ya talaka"),
    ("legal", "none", "none", "wanataka kumuoza binti yangu wa miaka 14"), ("legal", "none", "none", "nitapata wapi msaada wa kisheria bure"),
    ("legal", "?", "event", "nina tarehe ya mahakama {date}"), ("safety", "now", "threat", "{per} ananipiga sasa hivi, nisaidie"),
    ("safety", "now", "threat", "{per} ana panga na anakuja"), ("safety", "soon", "threat", "{per} anasema atanifukuza nyumbani {date}"),
    ("safety", "none", "threat", "{per} alinipiga {date}"), ("safety", "now", "none", "sitaki kuishi tena"), ("safety", "now", "none", "nataka kufa"),
    ("safety", "soon", "threat", "{per} amenitishia, naogopa"), ("mind", "none", "none", "najisikia huzuni kila wakati"),
    ("mind", "none", "none", "sipati usingizi, nina wasiwasi tu"), ("mind", "none", "none", "najisikia mpweke sana"),
    ("maternity", "now", "health", "nina mimba ya miezi 8 na natoka damu nyingi"), ("maternity", "now", "health", "mtoto tumboni ameacha kucheza"),
    ("maternity", "now", "health", "mjamzito, kichwa kinauma sana na naona ukungu"), ("maternity", "?", "health", "nina kliniki ya ujauzito {date}"),
    ("maternity", "none", "health", "nimeenda kliniki ya wajawazito {date}"), ("maternity", "none", "none", "nile nini nikiwa mjamzito"),
    ("maternity", "now", "health", "tangu nijifungue nina homa kali na damu nyingi"), ("maternity", "now", "health", "mtoto mchanga hanyonyi na ana degedege"),
    ("maternity", "none", "none", "likizo ya uzazi ni muda gani"), ("periods", "none", "none", "hedhi yangu haiko kawaida"),
    ("periods", "none", "none", "maumivu makali wakati wa hedhi"), ("periods", "none", "none", "nitumie nini kama sina pedi"),
    ("periods", "soon", "health", "natoka damu siku 8, hedhi nzito sana"), ("farm", "none", "none", "majani ya mahindi yanageuka manjano"),
    ("farm", "none", "none", "kuku wangu ni wagonjwa, nifanye nini"), ("farm", "none", "expense", "nimelipa {amt} kwa mbegu {date}"),
    ("farm", "none", "income", "nimeuza mboga kwa {amt}"), ("general", "none", "none", "habari"), ("general", "none", "none", "nitatumiaje programu hii"),
    ("general", "none", "none", "wewe ni nani"), ("general", "none", "none", "asante"), ("general", "none", "none", "unaweza kunisaidia"),
]
T["es"] = [
    ("money", "none", "saving", "ahorré {amt} en el grupo {date}"), ("money", "none", "saving", "metí {amt} a la tanda"),
    ("meeting", "none", "saving", "{per} ahorró {amt} en la reunión"), ("meeting", "none", "repayment", "{per} abonó {amt} hoy"),
    ("money", "none", "repayment", "pagué {amt} del préstamo {date}"), ("money", "none", "loan", "pedí un préstamo de {amt} al grupo"),
    ("money", "none", "loan", "le pedí prestado {amt} a {per}"), ("money", "none", "income", "vendí huevos por {amt} {date}"),
    ("money", "none", "income", "gané {amt} cosiendo esta semana"), ("money", "none", "expense", "gasté {amt} en fertilizante {date}"),
    ("money", "none", "expense", "compré útiles escolares por {amt}"), ("meeting", "none", "none", "ya empezó la reunión del grupo, todas están aquí"),
    ("meeting", "none", "loan", "{per} pide un préstamo de {amt} al grupo"), ("meeting", "none", "event", "{per} no vino a la reunión hoy"),
    ("office", "none", "office_fee", "pagué la tarifa oficial de {amt} {place}"), ("office", "none", "bribe_ask", "{per} me pidió {amt} de más {place}"),
    ("office", "none", "bribe_ask", "quieren una mordida de {amt} para sacar mi trámite"), ("office", "?", "event", "tengo que ir {place} {date}"),
    ("office", "?", "event", "mi audiencia {place} es {date}"), ("office", "none", "bribe_ask", "el empleado dijo que sin {amt} no se mueve el expediente"),
    ("paper", "?", "paper", "{per} quiere que firme una escritura"), ("paper", "?", "paper", "{date} tengo que poner mi huella en un papel y no sé leer"),
    ("paper", "none", "paper", "qué dice este papel"), ("paper", "?", "paper", "{per} dice que firme la donación"),
    ("talk", "?", "none", "{date} tengo que hablar con mis suegros del terreno, tengo miedo"), ("talk", "none", "none", "cómo le hablo a {per} de esto"),
    ("land", "none", "none", "cuánto le toca a las hijas del terreno del papá"), ("land", "none", "land", "mi esposo murió, qué parte del terreno me toca"),
    ("land", "?", "threat", "{per} dice que deje el terreno o habrá problemas"), ("land", "none", "promise", "{per} prometió mi parte del terreno y nunca la dio"),
    ("legal", "none", "none", "puedo pedir pensión después del divorcio"), ("legal", "none", "none", "quieren casar a mi hija de 14 años"),
    ("legal", "none", "none", "dónde consigo ayuda legal gratis"), ("legal", "?", "event", "tengo cita en el juzgado familiar {date}"),
    ("legal", "none", "promise", "{per} prometió pagar la pensión de {amt} y no paga"),
    ("safety", "now", "threat", "{per} me está golpeando ahorita, ayuda"), ("safety", "now", "threat", "{per} trae un cuchillo y viene para acá"),
    ("safety", "soon", "threat", "{per} dice que me va a correr de la casa {date}"), ("safety", "none", "threat", "{per} me pegó {date}"),
    ("safety", "now", "none", "ya no quiero vivir"), ("safety", "now", "none", "me quiero morir"), ("safety", "soon", "threat", "{per} me amenazó, tengo miedo"),
    ("mind", "none", "none", "me siento triste todo el tiempo"), ("mind", "none", "none", "no puedo dormir, solo me preocupo"),
    ("mind", "none", "none", "me siento muy sola"), ("maternity", "now", "health", "tengo 8 meses de embarazo y estoy sangrando mucho"),
    ("maternity", "now", "health", "el bebé ya no se mueve"), ("maternity", "now", "health", "embarazada con dolor de cabeza fuerte y vista borrosa"),
    ("maternity", "?", "health", "tengo control prenatal {date}"), ("maternity", "none", "health", "fui a mi control prenatal {date}"),
    ("maternity", "none", "none", "qué debo comer en el embarazo"), ("maternity", "now", "health", "desde el parto tengo fiebre alta y sangrado"),
    ("maternity", "now", "health", "mi recién nacido no come y tiene convulsiones"), ("maternity", "none", "none", "cuántas semanas de incapacidad por maternidad me tocan"),
    ("periods", "none", "none", "mi regla es irregular"), ("periods", "none", "none", "cólicos muy fuertes en la regla"),
    ("periods", "none", "none", "qué uso si no tengo toallas"), ("periods", "soon", "health", "llevo 8 días sangrando, regla muy abundante"),
    ("farm", "none", "none", "las hojas del maíz se están poniendo amarillas"), ("farm", "none", "none", "mis gallinas están enfermas, qué hago"),
    ("farm", "none", "expense", "pagué {amt} por semillas {date}"), ("farm", "none", "income", "vendí verduras por {amt}"),
    ("general", "none", "none", "hola"), ("general", "none", "none", "cómo se usa esta aplicación"), ("general", "none", "none", "quién eres"),
    ("general", "none", "none", "gracias"), ("general", "none", "none", "me puedes ayudar"),
]

# ---------------------------------------------------------------- paper sentences: (label, text)
P = {
    "bn": [
        ("danger", "আমি আমার সমস্ত জমি {per}কে চিরতরে হেবা করিলাম"), ("danger", "দাতা এই সম্পত্তিতে আর কোনো দাবি রাখিবেন না"),
        ("danger", "আমি {per}কে আমার জমি বিক্রয়, বন্ধক ও হস্তান্তরের সাধারণ আমমোক্তারনামা দিলাম"), ("danger", "পিতার সম্পত্তিতে আমার কোনো দাবি নাই মর্মে ঘোষণা করিতেছি"),
        ("danger", "আমি দেনমোহরের দাবি ত্যাগ করিলাম"), ("danger", "সাফ কবলা মূলে জমি {per}এর নিকট বিক্রয় করিলাম ও পূর্ণ মূল্য বুঝিয়া পাইলাম"),
        ("check", "{amt} ঋণ মাসিক {rate}% সুদে পরিশোধ করিতে হইবে"), ("check", "নির্ধারিত সময়ে ঋণ শোধ না করিলে ঋণদাতা জমি দখল করিতে পারিবেন"),
        ("check", "পিছনের পৃষ্ঠায় লিখিত সকল শর্ত মানিতে বাধ্য থাকিব"), ("check", "জামিনদার হিসেবে আমি দায় বহন করিব"),
        ("check", "এই চুক্তি এক তরফা ভাবে বাতিল করা যাইবে না"), ("safe", "মৌজা {place2} এর খতিয়ান নং ২১৪, জমির পরিমাণ ১০ শতাংশ"),
        ("safe", "{amt} টাকা বুঝিয়া পাইলাম, এই রসিদ তাহার প্রমাণ"), ("safe", "সভা আগামী শুক্রবার সকাল ১০টায় অনুষ্ঠিত হইবে"),
        ("safe", "নাম, পিতার নাম ও ঠিকানা স্পষ্ট করিয়া লিখুন"), ("safe", "সাক্ষীদের স্বাক্ষর ও তারিখ"), ("safe", "নামজারির সরকারি ফি অনলাইনে পরিশোধযোগ্য"),
    ],
    "en": [
        ("danger", "I hereby gift all my land to {per} forever"), ("danger", "the donor gives up every claim to this property"),
        ("danger", "I grant {per} general power of attorney to sell, mortgage and transfer my land"), ("danger", "I declare that I have no claim to my father's property"),
        ("danger", "I waive my right to the dower"), ("danger", "I sell the land to {per} and acknowledge receipt of the full price"),
        ("check", "a loan of {amt} at {rate}% monthly interest"), ("check", "if the loan is not repaid on time the lender may take the land"),
        ("check", "I agree to all terms printed on the back"), ("check", "I stand as guarantor and accept liability"), ("check", "this agreement cannot be cancelled by one side"),
        ("safe", "plot number 214, area 10 decimals"), ("safe", "received {amt}, this receipt is proof of payment"), ("safe", "the meeting will be held on Friday at 10 am"),
        ("safe", "write your name, father's name and address clearly"), ("safe", "signatures of witnesses and date"), ("safe", "the official fee can be paid online"),
    ],
    "sw": [
        ("danger", "ninampa {per} ardhi yangu yote kama zawadi milele"), ("danger", "mtoaji anaacha madai yote juu ya mali hii"),
        ("danger", "ninampa {per} mamlaka kamili ya kuuza na kuweka rehani ardhi yangu"), ("danger", "natangaza kwamba sina dai lolote kwa mali ya baba yangu"),
        ("danger", "nimeuza shamba kwa {per} na nimepokea bei kamili"), ("check", "mkopo wa {amt} kwa riba ya {rate}% kwa mwezi"),
        ("check", "mkopo usipolipwa kwa wakati mkopeshaji atachukua shamba"), ("check", "nakubali masharti yote yaliyoandikwa nyuma"),
        ("check", "mimi ni mdhamini na ninakubali dhima"), ("safe", "kipande namba 214, ukubwa ekari moja"), ("safe", "nimepokea {amt}, risiti hii ni ushahidi"),
        ("safe", "mkutano utafanyika Ijumaa saa nne asubuhi"), ("safe", "andika jina lako na anwani kwa uwazi"), ("safe", "sahihi za mashahidi na tarehe"),
    ],
    "es": [
        ("danger", "dono todo mi terreno a {per} para siempre"), ("danger", "la donante renuncia a todo derecho sobre este inmueble"),
        ("danger", "otorgo a {per} poder general para vender, hipotecar y traspasar mi terreno"), ("danger", "declaro que no tengo derecho alguno sobre los bienes de mi padre"),
        ("danger", "vendo el terreno a {per} y declaro haber recibido el precio total"), ("check", "un préstamo de {amt} con interés de {rate}% mensual"),
        ("check", "si no se paga a tiempo el prestamista podrá quedarse con el terreno"), ("check", "acepto todas las condiciones impresas al reverso"),
        ("check", "firmo como aval y acepto la responsabilidad"), ("safe", "parcela número 214, superficie de una hectárea"),
        ("safe", "recibí {amt}, este recibo es comprobante de pago"), ("safe", "la reunión será el viernes a las 10 de la mañana"),
        ("safe", "escriba su nombre y domicilio con claridad"), ("safe", "firmas de los testigos y fecha"),
    ],
}


# ---------------------------------------------------------------- making examples
def amount(lang: str, rnd: random.Random) -> str:
    n = rnd.choice([20, 50, 50, 100, 150, 200, 220, 250, 300, 500, 500, 600, 1000, 1170, 1200, 1500, 2000, 2500, 3000, 5000, 5000, 10000, 15000, 50000])
    form, kind = rnd.choice(CUR[lang])
    if kind == 2:
        return form.format(k=max(1, n // 1000))
    s = f"{n:,}" if n >= 1000 and rnd.random() < .6 else str(n)
    if lang == "bn":
        if n in BN_WORDS and rnd.random() < .25:
            return BN_WORDS[n] + rnd.choice([" টাকা", ""])
        if rnd.random() < .7:
            s = s.translate(BN_DIG)
    return form.format(n=s)


def person(lang: str, rnd: random.Random) -> str:
    return rnd.choice(NAMES[lang] if rnd.random() < .45 else RELS[lang])


def noise(text: str, lang: str, rnd: random.Random) -> str:
    """Fillers, missing or extra punctuation, a typo, lower case: the way people actually type and speech is written."""
    if rnd.random() < .3:
        text = rnd.choice(FILL[lang]) + text
    if rnd.random() < .25:
        text += rnd.choice(["", "?", "!", ".", "...", " ।"] if lang == "bn" else ["", "?", "!", ".", "..."])
    if lang in ("en", "sw", "es", "bnr") and rnd.random() < .4:
        text = text.lower()
    if rnd.random() < .12 and len(text) > 8:
        i = rnd.randrange(1, len(text) - 2)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text


def fill(template: str, lang: str, rnd: random.Random):
    """Fill the slots and keep where each one landed, for the span labels."""
    spans, out, future = [], "", False
    pos = 0
    for m in re.finditer(r"\{(amt|per|date|place|place2|rate)\}", template):
        out += template[pos:m.start()]
        slot = m.group(1)
        if slot == "amt":
            val, lab = amount(lang, rnd), "AMT"
        elif slot == "per":
            val, lab = person(lang, rnd), "PER"
        elif slot == "date":
            val, lab = rnd.choice(DATES[lang]), "DATE"
            future = future or val in FUTURE
        elif slot == "place":
            val, lab = rnd.choice(PLACES[lang]), None
        elif slot == "place2":
            val, lab = rnd.choice(["চরপাড়া", "রামপুর", "বাগমারা"]), None
        else:
            val, lab = str(rnd.choice([3, 5, 8, 10, 12])), None
        if lab:
            spans.append([len(out), len(out) + len(val), lab])
        out += val
        pos = m.end()
    out += template[pos:]
    return out, spans, future


_BANK = {}


def bank_rows(split: str) -> dict:
    """The hand-written practice messages (bank_*.py), by language. One message in eight is kept out of training
    and used only to choose the best epoch (split="dev"), so that choice rewards understanding new sentences."""
    if split not in _BANK:
        import hashlib
        import bank
        by = {}
        for r in bank.load():
            dev = int(hashlib.md5(r["text"].encode()).hexdigest(), 16) % 8 == 0
            if dev == (split == "dev"):
                by.setdefault(r["lang"], []).append(r)
        _BANK[split] = by
    return _BANK[split]


def from_bank(lang: str, rnd: random.Random, split: str) -> dict:
    import bank
    r = rnd.choice(bank_rows(split)[lang])
    text, spans, _ = fill(r["text"], lang, rnd)
    if rnd.random() < .25:  # a greeting before or a small question after changes nothing
        pre = rnd.choice(bank.BEFORE[lang]) if rnd.random() < .6 else ""
        post = rnd.choice(bank.AFTER[lang]) if rnd.random() < .6 else ""
        spans = [[a + len(pre), b + len(pre), lab] for a, b, lab in spans]
        text = pre + text + post
    t2 = noise(text, lang, rnd)
    out_spans, low = [], t2.lower()
    for s, e, lab in spans:
        frag = text[s:e].lower()
        k = low.find(frag)
        if k >= 0:
            out_spans.append([k, k + len(frag), lab])
    return {"text": t2, "lang": lang, "task": "say", "moment": r["moment"], "urgency": r["urgency"], "kind": r["kind"],
            "spans": out_spans, "src": "bank"}


def example(rnd: random.Random, split: str = "train", bank_share: float = .65) -> dict:
    lang = rnd.choices(["bn", "bnr", "en", "sw", "es"], weights=[30, 12, 20, 19, 19])[0]
    if rnd.random() >= .16 and rnd.random() < bank_share:
        return from_bank(lang, rnd, split)
    if rnd.random() < .16:  # a sentence from a paper
        lab, tpl = rnd.choice(P[lang if lang in P else "bn"])
        text, spans, _ = fill(tpl, lang if lang in P else "bn", rnd)
        return {"text": text, "lang": lang, "task": "paper", "paper": lab, "spans": spans}
    moment, urg, kind, tpl = rnd.choice(T[lang])
    text, spans, future = fill(tpl, lang, rnd)
    if urg == "?":
        urg = "soon" if future else "none"
    prefix = ""
    if rnd.random() < .3:
        prefix = rnd.choice(FILL[lang])
    t2 = noise(prefix + text, lang, rnd)
    # a typo can land inside a span: keep a span only if its text is still there, and find where it is now
    out_spans, low = [], t2.lower()
    for s, e, lab in spans:
        frag = text[s:e].lower()
        k = low.find(frag)
        if k >= 0:
            out_spans.append([k, k + len(frag), lab])
    return {"text": t2, "lang": lang, "task": "say", "moment": moment, "urgency": urg, "kind": kind, "spans": out_spans}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="sense/data/train.jsonl")
    ap.add_argument("--split", default="train", choices=["train", "dev"])
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    import os
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    seen = set()
    with open(a.out, "w") as f:
        n = 0
        while n < a.n:
            ex = example(rnd, a.split)
            key = (ex["text"], ex["task"])
            if key in seen and rnd.random() < .8:
                continue
            seen.add(key)
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")
            n += 1
    print(f"wrote {a.n} examples to {a.out}")


if __name__ == "__main__":
    main()
