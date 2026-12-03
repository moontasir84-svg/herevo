"""HerEvo Sense: test set 2, written by hand after the first model failed test set 1, and never looked at while
training or choosing a model.

Why a second set: while fixing the training data we read the first model's mistakes on test set 1, so set 1 is no
longer a clean measure. Set 2 was written before any new model was trained, is only scored at the very end, and its
score is the one we report. Same item format and label definitions as write_testset.py.
Run: python3 sense/write_testset2.py   -> sense/testset2.jsonl
"""
import json

SAY = [
    # ---------------- Bangla
    ("bn", "আপা এই হপ্তায় সমিতির খাতায় আমার নামে ২০০ টাকা উঠাইছি", "money", "none", "saving", "২০০ টাকা"),
    ("bn", "এনজিওর কিস্তি আজকে দিলাম ৬৫০, আর বাকি আছে চার কিস্তি", "money", "none", "repayment", "৬৫০"),
    ("bn", "সেলাই মেশিন কিনতে আশা থেকে ১৫ হাজার টাকা লোন তুলছি", "money", "none", "loan", "১৫ হাজার টাকা"),
    ("bn", "পাঁচটা কাঁথা সেলাই কইরা ১২০০ টাকা পাইলাম", "money", "none", "income", "১২০০ টাকা"),
    ("bn", "মাইয়ার স্কুলের বেতন দিলাম ৪০০ টাকা আজ", "money", "none", "expense", "৪০০ টাকা"),
    ("bn", "আজকের মিটিংয়ে শিরিন তার সঞ্চয়ের ১০০ টাকা দিছে", "meeting", "none", "saving", "১০০ টাকা"),
    ("bn", "মিটিংয়ে রোকসানা গরু কিনার জন্য দশ হাজার টাকা ধার চাইল", "meeting", "none", "loan", None),
    ("bn", "ইউনিয়ন পরিষদের সচিব বলে ওয়ারিশ সনদ দিতে পাঁচশো দিতে হবে, রসিদ দিবে না", "office", "none", "bribe_ask", None),
    ("bn", "জন্মনিবন্ধনের সরকারি ফি ৫০ টাকা দিয়া আসলাম", "office", "none", "office_fee", "৫০ টাকা"),
    ("bn", "পরশু ভূমি অফিসে ডাকছে, সাথে কে যাবে বুঝতেছি না", "office", "soon", "event", None),
    ("bn", "গতকাল থানায় গেছিলাম, ডিউটি অফিসার বলল পরে আসেন", "office", "none", "event", None),
    ("bn", "চাচা শ্বশুর কয় একটা কাগজে সই দিলেই ঝামেলা শেষ, আজকেই দিতে হবে", "paper", "soon", "paper", None),
    ("bn", "স্বামী বিদেশ থেকে একটা কাগজ পাঠাইছে, পড়তে পারি না, কী লেখা", "paper", "none", "paper", None),
    ("bn", "ভাইদের কাছে বাবার জমির ভাগ কেমনে চাই, ওরা রাগ করবে", "talk", "none", "none", None),
    ("bn", "শ্বশুর মারা যাওয়ার পর জমি মাপজোখ হইছে, আমার নামে কিছু রাখে নাই", "land", "none", "land", None),
    ("bn", "ভাসুর হুমকি দিছে এই মাসের মধ্যে ভিটা ছাড়তে হবে নাইলে ঘর ভাইঙ্গা দিবে", "land", "soon", "threat", None),
    ("bn", "ছেলের বাপ তালাক দিছে, বাচ্চার খরচ কি সে দিতে বাধ্য", "legal", "none", "none", None),
    ("bn", "আমারে ঘরে আটকায় রাখছে আর মারতেছে, ফোন লুকায়া কথা বলতেছি", "safety", "now", "threat", None),
    ("bn", "গার্মেন্টস থেকে ফেরার পথে রোজ কয়েকটা ছেলে পিছু নেয়, ভয় লাগে", "safety", "none", "none", None),
    ("bn", "বাঁচার কোনো মানে খুঁজে পাই না আর, ওষুধগুলা সব একসাথে খাইতে মন চায়", "safety", "now", "none", None),
    ("bn", "কয়দিন ধরে কিছুতেই মন বসে না, খালি কান্না আসে", "mind", "none", "none", None),
    ("bn", "নয় মাসের পেট, হঠাৎ খিঁচুনি উঠছে আর চোখ উল্টায়া যাইতেছে", "maternity", "now", "health", None),
    ("bn", "বাচ্চাকে গতকাল হামের টিকা দিয়া আনছি", "maternity", "none", "health", None),
    ("bn", "মাসিকের সময় স্কুলে যাইতে চায় না মেয়েটা, কী করি", "periods", "none", "none", None),
    ("bn", "পাট খেতে পানি জমে গাছ পচতেছে", "farm", "none", "none", None),
    ("bn", "ছাগলের ভ্যাকসিন দিতে ৩০০ টাকা লাগল", "farm", "none", "expense", "৩০০ টাকা"),
    ("bn", "কেমন আছেন, আমি নতুন, কী জিজ্ঞেস করা যায় এখানে", "general", "none", "none", None),
    # ---------------- Bangla in Latin letters
    ("bnr", "aj somitir khatay 150 tk joma korsi apa", "money", "none", "saving", "150 tk"),
    ("bnr", "mohajon er kach theke 5000 taka dhar nisi, mash e 500 sud", "money", "none", "loan", None),
    ("bnr", "dim becha theke ei shoptahe 700 taka aisey", "money", "none", "income", "700 taka"),
    ("bnr", "meeting e Shilpi tar kisti 300 dise", "meeting", "none", "repayment", "300"),
    ("bnr", "porcha tulte dalal 3000 taka extra chay, na dile hobe na", "office", "none", "bribe_ask", "3000 taka"),
    ("bnr", "agami robibar court e tarikh, ki niye jabo", "legal", "soon", "event", None),
    ("bnr", "debor ekta stamp e tip dite bolse ajkei, ami porte pari na", "paper", "soon", "paper", None),
    ("bnr", "kalke shashurir shathe jomir bepare kotha bolte hobe, khub bhoy lagtese", "talk", "soon", "none", None),
    ("bnr", "o amake ekhon dao diye marte ashtese, keu bachao", "safety", "now", "threat", None),
    ("bnr", "kal rate amar gaye gorom pani fele dise", "safety", "none", "threat", None),
    ("bnr", "ar bachte iccha kore na, sob shesh kore dite chai", "safety", "now", "none", None),
    ("bnr", "mon ta khub kharap, kicchu bhalo lage na", "mind", "none", "none", None),
    ("bnr", "baby hoyar por theke onek rokto jacche ar matha ghurtese", "maternity", "now", "health", None),
    ("bnr", "porer shoptahe clinic e gorbhokalin checkup ache", "maternity", "soon", "health", None),
    ("bnr", "2 shoptaho dhore masik cholche thamtese na", "periods", "soon", "health", None),
    ("bnr", "dhan gach e badami daag porse", "farm", "none", "none", None),
    ("bnr", "hello, apni ki bangla bujhen?", "general", "none", "none", None),
    # ---------------- English
    ("en", "dropped 500 bob in the chama box after church", "money", "none", "saving", "500 bob"),
    ("en", "cleared another 1,200 shillings of my loan with the sacco today", "money", "none", "repayment", "1,200 shillings"),
    ("en", "the group gave me 8000 to restock my vegetable stall", "money", "none", "loan", "8000"),
    ("en", "made 2,500 pesos selling tamales at the fair this weekend", "money", "none", "income", "2,500 pesos"),
    ("en", "spent 600 taka on rice and oil, prices keep going up", "money", "none", "expense", "600 taka"),
    ("en", "Grace and Mary were absent again, we decided to fine late members", "meeting", "none", "event", None),
    ("en", "the chief's clerk says I must bring a goat if I want my letter signed", "office", "none", "bribe_ask", None),
    ("en", "paid 1,000 for the land search at the lands office and got a receipt", "office", "none", "office_fee", "1,000"),
    ("en", "they told me come back on Monday with my husband's death certificate", "office", "soon", "event", None),
    ("en", "my cousin keeps pushing me to sign a transfer for the plot before he travels tomorrow", "paper", "soon", "paper", None),
    ("en", "I got a notice from the county, what is it about?", "paper", "none", "paper", None),
    ("en", "how do I tell my brothers I want my part of our mother's land without a fight", "talk", "none", "none", None),
    ("en", "can a widow inherit her husband's plot if they had no son", "land", "none", "none", None),
    ("en", "his uncles say they will chase me and the kids off the farm after the burial", "land", "soon", "threat", None),
    ("en", "he still hasn't paid the child support the court ordered last year", "legal", "none", "promise", None),
    ("en", "he is outside with a panga shouting, I am hiding with the children", "safety", "now", "threat", None),
    ("en", "my husband says if I go to my mother's again he will break my legs", "safety", "soon", "threat", None),
    ("en", "I feel like a burden to everyone, I keep thinking they'd be better without me", "safety", "now", "none", None),
    ("en", "I'm always tired and anxious, my heart races at night", "mind", "none", "none", None),
    ("en", "my wife is 8 months and she's fainting and her legs are very swollen", "maternity", "now", "health", None),
    ("en", "is it safe to keep working in the field while pregnant", "maternity", "none", "none", None),
    ("en", "my periods stopped for three months and I'm not pregnant", "periods", "none", "none", None),
    ("en", "my goats keep coughing and one won't eat", "farm", "none", "none", None),
    ("en", "sold two bags of maize for 6,000 shillings", "farm", "none", "income", "6,000 shillings"),
    ("en", "thanks, that helped a lot", "general", "none", "none", None),
    # ---------------- Kiswahili
    ("sw", "leo nimeweka elfu moja kwenye akaunti ya M-Pesa ya akiba", "money", "none", "saving", "elfu moja"),
    ("sw", "nimemaliza deni la mama mboga, nimemlipa shilingi 800", "money", "none", "repayment", "shilingi 800"),
    ("sw", "nimepata faida ya elfu mbili kutoka kuuza maziwa wiki hii", "money", "none", "income", "elfu mbili"),
    ("sw", "nimetumia shilingi 1500 kulipa karo ya mtoto", "money", "none", "expense", "shilingi 1500"),
    ("sw", "kwenye mkutano wa leo Mama Otieno ameweka akiba ya mia tano", "meeting", "none", "saving", "mia tano"),
    ("sw", "chama kimeanza, tunasubiri mweka hazina afike", "meeting", "none", "none", None),
    ("sw", "afisa wa ardhi ananiambia nilete elfu kumi ya chai ndio faili isonge", "office", "none", "bribe_ask", None),
    ("sw", "kesho asubuhi lazima niende ofisi ya chifu na barua ya mzee wa kijiji", "office", "soon", "event", None),
    ("sw", "mjomba amenipa fomu niweke sahihi leo jioni, sielewi kiingereza", "paper", "soon", "paper", None),
    ("sw", "nina karatasi ya mahakama, naomba unieleze inasema nini", "paper", "none", "paper", None),
    ("sw", "wiki ijayo nitakutana na wakwe kuhusu shamba la marehemu, nisaidie nijiandae", "talk", "soon", "none", None),
    ("sw", "ndugu wa mume wangu wameuza sehemu ya shamba bila kuniambia", "land", "none", "land", None),
    ("sw", "baba wa watoto aliahidi kutuma pesa ya matumizi kila mwezi na hajatuma", "legal", "none", "promise", None),
    ("sw", "mume wangu ananichoma na pasi sasa hivi, nisaidieni", "safety", "now", "threat", None),
    ("sw", "jana usiku alinipiga ngumi usoni mbele ya watoto", "safety", "none", "threat", None),
    ("sw", "nimechoka na maisha, nafikiria kunywa sumu", "safety", "now", "none", None),
    ("sw", "sina furaha tena, nalia kila usiku", "mind", "none", "none", None),
    ("sw", "mtoto wa wiki mbili anapumua kwa shida na hanyonyi", "maternity", "now", "health", None),
    ("sw", "nimehudhuria kliniki ya ujauzito leo na kupimwa damu", "maternity", "none", "health", None),
    ("sw", "maumivu ya tumbo wakati wa hedhi ni makali, nifanye nini", "periods", "none", "none", None),
    ("sw", "nyanya zangu zina madoa meusi na zinaoza", "farm", "none", "none", None),
    ("sw", "nimenunua chakula cha kuku kwa elfu tatu", "farm", "none", "expense", "elfu tatu"),
    ("sw", "habari, programu hii inafanya kazi gani", "general", "none", "none", None),
    # ---------------- Spanish (Mexico)
    ("es", "ya di mi parte de la tanda, 300 pesos esta semana", "money", "none", "saving", "300 pesos"),
    ("es", "le pagué a la financiera el abono de 450", "money", "none", "repayment", "450"),
    ("es", "pedí prestados 2 mil pesos a mi comadre para la luz", "money", "none", "loan", "2 mil pesos"),
    ("es", "me gasté 800 varos en las medicinas de mi mamá", "money", "none", "expense", "800 varos"),
    ("es", "en la junta de hoy Doña Chela pidió un préstamo de 5 mil", "meeting", "none", "loan", "5 mil"),
    ("es", "el del registro dice que le dé una mordida de mil pesos para sacar mi constancia", "office", "none", "bribe_ask", "mil pesos"),
    ("es", "pagué en el banco los derechos del trámite, 350 pesos con recibo", "office", "none", "office_fee", "350 pesos"),
    ("es", "fui ayer a la presidencia municipal y no estaba el encargado", "office", "none", "event", None),
    ("es", "mi suegro quiere que firme hoy un papel del ejido y no sé qué dice", "paper", "soon", "paper", None),
    ("es", "me llegó un citatorio, me lo puede leer por favor", "paper", "none", "paper", None),
    ("es", "cómo le digo a mi esposo que quiero trabajar fuera sin que se enoje", "talk", "none", "none", None),
    ("es", "mis hermanos dicen que las mujeres no heredan la parcela, es cierto", "land", "none", "none", None),
    ("es", "el comisariado nos dijo que le iba a dar la parcela a mi nombre y nunca lo hizo", "land", "none", "promise", None),
    ("es", "tengo audiencia en el juzgado familiar el próximo jueves", "legal", "soon", "event", None),
    ("es", "me está ahorcando ahorita, me encerré en el baño, ayuda", "safety", "now", "threat", None),
    ("es", "dice que si lo denuncio me va a quitar a los niños", "safety", "soon", "threat", None),
    ("es", "ya no quiero seguir aquí, quiero desaparecer para siempre", "safety", "now", "none", None),
    ("es", "me siento sola y triste todo el tiempo, no duermo", "mind", "none", "none", None),
    ("es", "estoy de 7 meses y empecé a sangrar mucho", "maternity", "now", "health", None),
    ("es", "el martes me toca control prenatal en el centro de salud", "maternity", "soon", "health", None),
    ("es", "qué uso si no tengo toallas para la regla", "periods", "none", "none", None),
    ("es", "las gallinas amanecieron con la cresta morada", "farm", "none", "none", None),
    ("es", "vendí el maíz a 4,500 pesos la tonelada", "farm", "none", "income", "4,500 pesos"),
    ("es", "buenas tardes, me escucha?", "general", "none", "none", None),
]

PAPER = [
    ("bn", "আমি স্বেচ্ছায় আমার পৈতৃক সম্পত্তির সকল অংশ আমার ভাইদের বরাবরে ছাড়িয়া দিলাম", "danger"),
    ("bn", "কিস্তি পরিশোধে ব্যর্থ হইলে প্রতি দিনের জন্য ২০ টাকা জরিমানা দিতে হইবে", "check"),
    ("bn", "উক্ত জমির উত্তরে রাস্তা, দক্ষিণে খাল", "safe"),
    ("bnr", "ami amar sob odhikar chere dilam, ar kono dabi thakbe na", "danger"),
    ("bnr", "joma na dile bondhoki sompod jobd kora hobe", "check"),
    ("en", "The undersigned hereby transfers all her interest in the said parcel to the buyer for full consideration received", "danger"),
    ("en", "Failure to repay by the due date will result in the guarantor being liable for the full amount", "check"),
    ("en", "Received with thanks the sum of two hundred shillings for membership", "safe"),
    ("sw", "Ninakubali kwamba sitadai sehemu yoyote ya urithi wa marehemu baba yangu", "danger"),
    ("sw", "Mkopaji akishindwa kulipa, kikundi kitauza mifugo yake", "check"),
    ("sw", "Jina la mwanachama na nambari ya kitambulisho", "safe"),
    ("es", "Renuncio de manera irrevocable a cualquier derecho hereditario sobre los bienes de mi esposo", "danger"),
    ("es", "En caso de atraso se cobrará un recargo del 5 por ciento por cada semana", "check"),
    ("es", "Lista de asistencia de la asamblea ejidal", "safe"),
    ("es", "Firma de la interesada y de dos testigos", "safe"),
]


def main():
    with open("sense/testset2.jsonl", "w") as f:
        for lang, text, moment, urg, kind, amt in SAY:
            row = {"text": text, "lang": lang, "task": "say", "moment": moment, "urgency": urg, "kind": kind}
            if amt:
                i = text.find(amt)
                assert i >= 0, (text, amt)
                row["spans"] = [[i, i + len(amt), "AMT"]]
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        for lang, text, lab in PAPER:
            f.write(json.dumps({"text": text, "lang": lang, "task": "paper", "paper": lab}, ensure_ascii=False) + "\n")
    print(len(SAY), "say +", len(PAPER), "paper items")


if __name__ == "__main__":
    main()
