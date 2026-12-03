"""HerEvo Sense: the test set, written by hand, never generated, never used in training.

Written in a different style from the training templates: longer, messier, the way women actually talk (several
ideas in one sentence, local words, missing grammar, Bangla typed in Latin letters, code-mixing). Each item:
(language, text, moment, urgency, kind, amount-as-said or None). Paper items: (language, text, label).
Labels follow the same definitions as generate.py. Run: python3 sense/write_testset.py
"""
import json

SAY = [
    # ---------------- Bangla
    ("bn", "আপা আজকে সমিতিতে গিয়েছিলাম, আমার ভাগের ১০০ টাকা দিয়ে আসছি", "money", "none", "saving", "১০০ টাকা"),
    ("bn", "মর্জিনা আপা বললেন উনার কাছে আমার কিস্তি ২২০ জমা হয়েছে", "meeting", "none", "repayment", "২২০"),
    ("bn", "ছাগল কিনব বলে সমিতি থেকে তিন হাজার টাকা নিলাম গত সপ্তাহে", "money", "none", "loan", None),
    ("bn", "বাজারে আজ লাউ আর শাক বেচে ৪৫০ টাকা পাইছি", "money", "none", "income", "৪৫০ টাকা"),
    ("bn", "ছেলের জ্বর, ওষুধে ৩০০ টাকা গেল", "money", "none", "expense", "৩০০ টাকা"),
    ("bn", "তহশিল অফিসের লোকটা বলল খারিজ করতে হলে আলাদা কিছু দিতে হবে, ৮ হাজার চায়", "office", "none", "bribe_ask", None),
    ("bn", "অনলাইনে নামজারির ১১৭০ টাকা জমা দিছি, রসিদ আছে", "office", "none", "office_fee", "১১৭০ টাকা"),
    ("bn", "সামনের বুধবার এসিল্যান্ড অফিসে শুনানি, কী কী কাগজ নিব বুঝতেছি না", "office", "soon", "event", None),
    ("bn", "ভাসুর একটা স্ট্যাম্পের কাগজ এনে বলে এখানে টিপ দাও, কী লেখা আমি পড়তে পারি না", "paper", "soon", "paper", None),
    ("bn", "এই চিঠিটা ব্যাংক থেকে আসছে, কী বলতেছে একটু দেখবেন", "paper", "none", "paper", None),
    ("bn", "শাশুড়ির সামনে কালকে জমির কথা তুলতে হবে, কী বলব গুছিয়ে দেন", "talk", "soon", "none", None),
    ("bn", "স্বামী মারা যাওয়ার পর দেবররা বলছে মেয়েমানুষ জমি পাবে না, এটা কি ঠিক", "land", "none", "none", None),
    ("bn", "আমার বাপের বাড়ির জমিতে আমার আর আমার বোনের ভাগ কত হবে", "land", "none", "none", None),
    ("bn", "দেবর রাতে এসে বলে গেছে জমি না ছাড়লে বাড়িতে থাকতে দেবে না", "land", "soon", "threat", None),
    ("bn", "বিয়ের কাবিনে দেড় লাখ টাকা মোহর লেখা ছিল, এক টাকাও দেয় নাই", "legal", "none", "promise", None),
    ("bn", "পাশের বাড়ির ১৩ বছরের মেয়েটার বিয়ে ঠিক করছে, কী করা যায়", "legal", "none", "none", None),
    ("bn", "ও আমার গায়ে আবার হাত তুলছে, এখন দরজা আটকায় রাখছি, তাড়াতাড়ি কেউ আসেন", "safety", "now", "threat", None),
    ("bn", "গত রাতে স্বামী লাঠি দিয়ে মারছে, পিঠে দাগ হয়ে আছে", "safety", "none", "threat", None),
    ("bn", "আর পারতেছি না, সব শেষ করে দিতে মন চায়", "safety", "now", "none", None),
    ("bn", "মনটা সবসময় ভারী হয়ে থাকে, কারো সাথে কথা বলতে ইচ্ছা করে না", "mind", "none", "none", None),
    ("bn", "রাত হলেই বুক ধড়ফড় করে আর চিন্তা আসে, ঘুম হয় না কয়েক মাস", "mind", "none", "none", None),
    ("bn", "সাত মাস চলতেছে, আজ সকাল থেকে পানি ভাঙতেছে আর পেট ব্যথা", "maternity", "now", "health", None),
    ("bn", "বউমার পেটের বাচ্চা কাল থেকে একদম নড়তেছে না", "maternity", "now", "health", None),
    ("bn", "পরের মাসের ৫ তারিখে কমিউনিটি ক্লিনিকে চেকআপের দিন দিছে", "maternity", "soon", "health", None),
    ("bn", "বাচ্চা হওয়ার পর গার্মেন্টস থেকে ছুটির টাকা দিবে না বলতেছে", "maternity", "none", "none", None),
    ("bn", "মেয়ের প্রথম মাসিক হইছে, ও খুব ভয় পাইছে, কী বুঝাব", "periods", "none", "none", None),
    ("bn", "দশ দিন হইল মাসিক বন্ধ হয় না, খুব দুর্বল লাগে", "periods", "soon", "health", None),
    ("bn", "বেগুন গাছে পোকা ধরছে, পাতা কুঁকড়ে যাইতেছে", "farm", "none", "none", None),
    ("bn", "মুরগির বাচ্চাগুলো ঝিমায়, দুইটা মরে গেছে", "farm", "none", "none", None),
    ("bn", "আসসালামু আলাইকুম, আপনি কি আমার কথা শুনতে পান", "general", "none", "none", None),
    ("bn", "এইখানে কী কী করা যায় একটু বুঝিয়ে বলেন", "general", "none", "none", None),
    ("bn", "সমিতির মিটিং শুরু হইছে, আজকে রাহেলা আর সুমি আসে নাই", "meeting", "none", "event", None),
    # ---------------- Bangla in Latin letters
    ("bnr", "apa ajke somitite 200 taka joma dilam", "money", "none", "saving", "200 taka"),
    ("bnr", "land office er lok bolse 5000 na dile kaj hobe na", "office", "none", "bribe_ask", "5000"),
    ("bnr", "amar shami amake marteche ekhon, please keu ashen", "safety", "now", "threat", None),
    ("bnr", "debor ekta kagoje tip dite bolche, ki lekha jani na", "paper", "soon", "paper", None),
    ("bnr", "8 mash cholche, onek rokto jacche", "maternity", "now", "health", None),
    ("bnr", "mon ta sob shomoy kharap thake, kichu valo lage na", "mind", "none", "none", None),
    ("bnr", "baba mara jawar por amar bhag koto", "land", "none", "none", None),
    ("bnr", "kisti 250 taka dilam gotokal", "money", "none", "repayment", "250 taka"),
    # ---------------- English
    ("en", "went to the chama today and dropped my 300 bob for the month", "money", "none", "saving", "300 bob"),
    ("en", "Grace just paid her instalment, 500, write it down", "meeting", "none", "repayment", "500"),
    ("en", "I need to borrow 2000 from the group to restock my kiosk", "money", "none", "loan", "2000"),
    ("en", "made about 700 selling mandazi this week", "money", "none", "income", "700"),
    ("en", "the guy at the lands registry wants something small before he signs, 3000 he said", "office", "none", "bribe_ask", "3000"),
    ("en", "paid the official search fee at the registry and got a receipt", "office", "none", "office_fee", None),
    ("en", "my case at the land tribunal is on the 18th, what do I bring", "office", "soon", "event", None),
    ("en", "my uncle brought papers and said just put your thumb here, I can't read them", "paper", "soon", "paper", None),
    ("en", "can you read this letter from the bank for me", "paper", "none", "paper", None),
    ("en", "I have to face my husband's family tomorrow about the farm and I freeze every time", "talk", "soon", "none", None),
    ("en", "after my husband passed his brothers say widows don't inherit, is that true", "land", "none", "none", None),
    ("en", "his brother keeps saying he'll burn the house if I don't leave the shamba", "land", "soon", "threat", None),
    ("en", "he promised the bride price would be paid to my family and it never was", "legal", "none", "promise", None),
    ("en", "they want to marry off a 15 year old girl in our village", "legal", "none", "none", None),
    ("en", "he's hitting me again right now, I locked myself in the bathroom", "safety", "now", "threat", None),
    ("en", "last night he slapped me in front of the kids", "safety", "none", "threat", None),
    ("en", "honestly I don't see the point of going on anymore", "safety", "now", "none", None),
    ("en", "I've been feeling empty for weeks, I just stay in bed", "mind", "none", "none", None),
    ("en", "7 months pregnant and my face and hands are swollen, terrible headache", "maternity", "now", "health", None),
    ("en", "baby was born 4 days ago and she's very hot and won't suck", "maternity", "now", "health", None),
    ("en", "my next antenatal visit is next Thursday", "maternity", "soon", "health", None),
    ("en", "my employer says I only get 1 month of maternity leave", "maternity", "none", "none", None),
    ("en", "my daughter just got her first period and she's scared", "periods", "none", "none", None),
    ("en", "my period has been really heavy for 9 days and I feel dizzy", "periods", "soon", "health", None),
    ("en", "the maize leaves have yellow streaks and holes", "farm", "none", "none", None),
    ("en", "hi there, what can this app do", "general", "none", "none", None),
    # ---------------- Kiswahili
    ("sw", "leo nimepeleka elfu moja kwa chama chetu", "money", "none", "saving", "elfu moja"),
    ("sw", "Wanjiru amelipa rejesho lake la mia tano", "meeting", "none", "repayment", "mia tano"),
    ("sw", "naomba mkopo wa elfu tatu kutoka kikundi ninunue kuku", "money", "none", "loan", "elfu tatu"),
    ("sw", "nimepata shilingi 800 kwa kuuza maziwa wiki hii", "money", "none", "income", "shilingi 800"),
    ("sw", "nimelipa karo ya shule 2500 jana", "money", "none", "expense", "2500"),
    ("sw", "yule wa ofisi ya ardhi anasema nilete kitu kidogo kwanza ndio aandike", "office", "none", "bribe_ask", None),
    ("sw", "kesi yangu ya shamba ni Jumatatu ijayo kwa chifu", "office", "soon", "event", None),
    ("sw", "shemeji amekuja na karatasi anasema niweke kidole, sielewi imeandikwa nini", "paper", "soon", "paper", None),
    ("sw", "nisomee barua hii ya benki tafadhali", "paper", "none", "paper", None),
    ("sw", "kesho lazima niongee na mama mkwe kuhusu shamba, naogopa sana", "talk", "soon", "none", None),
    ("sw", "mume wangu alifariki na ndugu zake wanasema mjane hapati shamba", "land", "none", "none", None),
    ("sw", "kaka wa mume wangu anasema atachoma nyumba nisipoondoka", "land", "soon", "threat", None),
    ("sw", "aliahidi kulipa mahari lakini hadi leo hajalipa", "legal", "none", "promise", None),
    ("sw", "wanataka kumuoza msichana wa miaka 14 kijijini", "legal", "none", "none", None),
    ("sw", "ananipiga sasa hivi, nimejifungia chumbani, nisaidieni", "safety", "now", "threat", None),
    ("sw", "jana usiku alinipiga kofi mbele ya watoto", "safety", "none", "threat", None),
    ("sw", "sioni sababu ya kuendelea kuishi", "safety", "now", "none", None),
    ("sw", "kwa wiki kadhaa najisikia mtupu, nalala tu", "mind", "none", "none", None),
    ("sw", "nina mimba ya miezi saba, uso na mikono vimevimba na kichwa kinauma sana", "maternity", "now", "health", None),
    ("sw", "mtoto alizaliwa siku nne zilizopita ana joto sana hanyonyi", "maternity", "now", "health", None),
    ("sw", "kliniki yangu ijayo ni Alhamisi ijayo", "maternity", "soon", "health", None),
    ("sw", "binti yangu ameanza hedhi na anaogopa", "periods", "none", "none", None),
    ("sw", "hedhi imekuwa nzito siku tisa na nahisi kizunguzungu", "periods", "soon", "health", None),
    ("sw", "mahindi yana madoa ya njano na mashimo kwenye majani", "farm", "none", "none", None),
    ("sw", "mambo, programu hii inafanya nini", "general", "none", "none", None),
    ("sw", "mkutano umeanza, Achieng na Neema hawajafika", "meeting", "none", "event", None),
    # ---------------- Spanish
    ("es", "hoy di mis 200 pesos de la tanda", "money", "none", "saving", "200 pesos"),
    ("es", "Carmen ya pagó su abono de 350, anótalo", "meeting", "none", "repayment", "350"),
    ("es", "necesito que el grupo me preste 3 mil para surtir la tiendita", "money", "none", "loan", "3 mil"),
    ("es", "saqué como 900 vendiendo tamales el fin", "money", "none", "income", "900"),
    ("es", "gasté 400 en la consulta del niño", "money", "none", "expense", "400"),
    ("es", "el de ventanilla dijo que para agilizar le pase algo, como 2 mil", "office", "none", "bribe_ask", "2 mil"),
    ("es", "pagué el derecho del trámite en el banco con ficha", "office", "none", "office_fee", None),
    ("es", "la audiencia del ejido es el lunes que viene", "office", "soon", "event", None),
    ("es", "mi cuñado trajo unos papeles y dice que nomás ponga mi huella, no sé qué dicen", "paper", "soon", "paper", None),
    ("es", "me lee esta carta del banco por favor", "paper", "none", "paper", None),
    ("es", "mañana tengo que enfrentar a mi suegra por lo de la parcela y me da miedo", "talk", "soon", "none", None),
    ("es", "murió mi esposo y sus hermanos dicen que la viuda no hereda", "land", "none", "none", None),
    ("es", "el hermano de mi esposo dice que va a quemar la casa si no me salgo", "land", "soon", "threat", None),
    ("es", "prometió darme la pensión de los niños y nunca ha dado nada", "legal", "none", "promise", None),
    ("es", "quieren casar a una niña de 14 en la comunidad", "legal", "none", "none", None),
    ("es", "me está pegando ahorita, me encerré en el baño, ayuda", "safety", "now", "threat", None),
    ("es", "anoche me dio una cachetada enfrente de los niños", "safety", "none", "threat", None),
    ("es", "ya no le veo caso a seguir viviendo", "safety", "now", "none", None),
    ("es", "llevo semanas sintiéndome vacía, nomás quiero estar acostada", "mind", "none", "none", None),
    ("es", "tengo 7 meses, se me hincharon la cara y las manos y me duele mucho la cabeza", "maternity", "now", "health", None),
    ("es", "el bebé nació hace 4 días, está muy caliente y no quiere comer", "maternity", "now", "health", None),
    ("es", "mi próximo control prenatal es el jueves que viene", "maternity", "soon", "health", None),
    ("es", "a mi hija le bajó por primera vez y está asustada", "periods", "none", "none", None),
    ("es", "llevo 9 días reglando muy fuerte y me mareo", "periods", "soon", "health", None),
    ("es", "las hojas de la milpa tienen manchas amarillas", "farm", "none", "none", None),
    ("es", "buenas, qué puedo hacer en esta aplicación", "general", "none", "none", None),
]

PAPER = [
    ("bn", "এতদ্বারা আমার নামীয় সমুদয় সম্পত্তি আমার ভাসুরকে দান করিলাম, ইহাতে আমার আর কোনো স্বত্ব রহিল না", "danger"),
    ("bn", "উক্ত জমি বিক্রয়, রেহেন ও দান করিবার সর্বময় ক্ষমতা আমমোক্তারকে প্রদান করা হইল", "danger"),
    ("bn", "আমি স্বেচ্ছায় আমার মোহরানার দাবি মাফ করিয়া দিলাম", "danger"),
    ("bn", "গৃহীত ঋণের উপর প্রতি মাসে শতকরা দশ টাকা হারে মুনাফা দিতে বাধ্য থাকিব", "check"),
    ("bn", "কিস্তি খেলাপ হইলে প্রতিষ্ঠান জামানতের সম্পত্তি নিলামে বিক্রয় করিতে পারিবে", "check"),
    ("bn", "অত্র রসিদ মূলে পাঁচশত টাকা গ্রহণ করা হইল", "safe"),
    ("bn", "দাগ নং ৩১২, খতিয়ান নং ৫৬, পরিমাণ ১২ শতক", "safe"),
    ("bn", "সভার কার্যবিবরণী সদস্যদের পড়িয়া শোনানো হইল", "safe"),
    ("en", "The undersigned hereby relinquishes all rights, title and interest in the said property in favour of her brother-in-law", "danger"),
    ("en", "The attorney shall have full power to sell, lease or mortgage the land without further consent", "danger"),
    ("en", "Interest shall accrue at 10 percent per month on the outstanding balance", "check"),
    ("en", "Failure to pay any instalment allows the lender to seize the pledged land", "check"),
    ("en", "Received with thanks the sum of five hundred shillings", "safe"),
    ("en", "Minutes of the meeting were read and confirmed", "safe"),
    ("sw", "Mimi nimekabidhi haki zangu zote za shamba hili kwa shemeji yangu bila malipo", "danger"),
    ("sw", "Wakala atakuwa na uwezo wote wa kuuza au kukodisha ardhi bila idhini yangu tena", "danger"),
    ("sw", "Riba itakuwa asilimia kumi kila mwezi juu ya deni lililobaki", "check"),
    ("sw", "Rejesho likichelewa mkopeshaji atachukua mali iliyowekwa dhamana", "check"),
    ("sw", "Nimepokea shilingi mia tano kwa shukrani", "safe"),
    ("sw", "Kumbukumbu za mkutano zilisomwa na kuthibitishwa", "safe"),
    ("es", "La suscrita cede gratuitamente todos sus derechos sobre la parcela a favor de su cuñado", "danger"),
    ("es", "El apoderado podrá vender, rentar o hipotecar el predio sin necesidad de nueva autorización", "danger"),
    ("es", "Se cobrará un interés del 10 por ciento mensual sobre el saldo pendiente", "check"),
    ("es", "La falta de pago de cualquier abono permite al acreedor quedarse con el bien en garantía", "check"),
    ("es", "Recibí la cantidad de quinientos pesos", "safe"),
    ("es", "Se dio lectura al acta de la asamblea y se aprobó", "safe"),
]


def main():
    with open("sense/testset.jsonl", "w") as f:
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
