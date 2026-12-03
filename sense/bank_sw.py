"""Practice messages, Kiswahili (Kenya, with some Sheng and English). Made up by the team with AI assistance (Claude),
one situation per block, one message per line. {amt} and {per} are filled by generate.py. Never copied from the
test sets (checked by bank.py)."""

B = {
"money-saving": """
nimeweka {amt} kwenye kisanduku cha akiba usiku huu
wiki hii nimefanikiwa kuweka {amt} kando kwa karo
nimehifadhi {amt} kwenye M-Shwari
leo chama imechanga na mchango wangu ni {amt}
nimeongeza {amt} kwenye akiba ya kikundi
kila Ijumaa naweka {amt} kwa merry-go-round
nimeweka {amt} benki leo
pesa ya maziwa nimeweka {amt} kama akiba
nimempa mweka hazina {amt} ya akiba yangu
akiba yangu imeongezeka {amt} leo
""",
"money-repay": """
nimemlipa mkopeshaji {amt} leo, bado deni lipo
rejesho langu la {amt} kwa Faulu limelipwa
nimepunguza deni la {per} kwa {amt}
nimetuma {amt} kwa afisa wa mkopo
nimerudisha {amt} kwa kikundi pamoja na riba
nimemaliza kulipa {amt} ya mwisho ya mkopo
nimelipa sacco {amt} asubuhi hii
deni la duka nimelipa {amt}
nimemrudishia {per} {amt}
""",
"money-loan": """
nimechukua {amt} kutoka sacco kununua cherehani
nimekopa {amt} kwa {per} kulipa hospitali
naweza kupata mkopo wa {amt} kufungua kibanda
shirika limekubali mkopo wangu wa {amt} wa mbuzi
{per} amenikopesha {amt}, nitarudisha baada ya mavuno
nimechukua Fuliza ya {amt}
nimeomba {per} {amt} nilipe kodi
nimekopa {amt} kwa riba kubwa
chama kimenipa mkopo wa {amt} kuanza ufugaji wa kuku
""",
"money-income": """
nimeuza kuku watatu kwa {amt} sokoni
kushona nguo kumeniletea {amt} wiki hii
nimepata {amt} kwa kufua nguo mjini
{per} amenitumia {amt} kutoka Saudi
kibanda kimeleta {amt} leo
nimeuza vikapu kwa {amt}
nimelipwa {amt} kwa kuchuma majani chai
maziwa ya ng'ombe yameleta {amt} wiki hii
nimepata mshahara wa {amt} kutoka mjengo
kuuza chapati stage kumeniletea {amt}
""",
"money-expense": """
nimetumia {amt} kwa daktari na dawa ya mtoto
nimelipa kodi ya nyumba {amt}
unga na sukari vimechukua {amt}
sare ya shule imenigharimu {amt}
nauli ya matatu kwenda na kurudi ni {amt}
nimenunua tokeni ya stima ya {amt}
nimetumia {amt} kurekebisha paa kabla ya mvua
gesi ya kupikia imegharimu {amt}
nimelipa {amt} kwa mazishi ya mama
nimelipa ada ya mtihani {amt}
""",
"meeting-saving": """
{per} ameweka {amt} ya akiba kwenye mkutano wa leo
andika kwamba {per} ameweka {amt} wiki hii
{per} amechanga {amt} kwa mfuko wa kikundi
{per} ameleta {amt} kwa chama leo
akiba ya kikundi: {per} {amt}
mwanachama {per} ameweka {amt}
{per} ameongeza {amt} kwa hisa zake
""",
"meeting-repay": """
{per} amerejesha {amt} ya mkopo wake mkutanoni
{per} amelipa rejesho la {amt} leo
andika rejesho la {per} {amt}
{per} amepunguza deni la kikundi kwa {amt}
mweka hazina amepokea {amt} kutoka kwa {per} kwa mkopo
{per} amemaliza mkopo, {amt} ya mwisho imelipwa
""",
"meeting-loan": """
{per} anaomba kikundi {amt} kununua ng'ombe
kikundi kimekubali kumkopesha {per} {amt}
{per} anataka mkopo wa {amt}, tukubali?
tumempa {per} {amt} kutoka mfuko wa kikundi
{per} ameomba {amt} kwa karo ya binti yake
wanachama wamepiga kura kumpa {per} {amt}
""",
"meeting-absent": """
{per} hakuja mkutanoni leo
{per} amechelewa tena, tumemtoza faini
{per} ametuma ujumbe kwamba ni mgonjwa
tumeamua kukutana Alhamisi kuanzia sasa
{per} na wengine wawili hawakuwepo
leo tumemchagua mweka hazina mpya
{per} amekosa mikutano mitatu mfululizo
""",
"meeting-none": """
mkutano umeanza, wanachama kumi na mmoja wapo
tumekaa kwa chama ya kila wiki
tunakusanyika chini ya mwembe
mkutano utaanza baada ya maombi
mweka hazina anasoma kumbukumbu za wiki iliyopita
tunafungua sanduku la akiba sasa
""",
"office-fee": """
nimelipa ada rasmi ya {amt} kwa rekodi ya ardhi
nimelipa {amt} benki kwa cheti cha kuzaliwa
nimelipa {amt} kwa eCitizen, nina risiti
ada ya usajili {amt} imelipwa, nimepewa risiti
nimelipa ada ya mahakama {amt}
nimelipa {amt} kwa search ya title
ada ya kitambulisho kipya {amt} imelipwa
""",
"office-bribe": """
karani anataka {amt} ya ziada la sivyo faili haitasonga
{per} wa ofisi ya ardhi ameniomba {amt} chini ya meza
wanasema nilipe {amt} ya haraka kazi iishe leo
afisa ameniomba kitu kidogo, {amt}
dalali nje anasema nimpe {amt} atanisainishia
{per} amesema bila pesa ya chai {amt} hakuna kitu
wamedai {amt} zaidi ya ada, hakuna risiti
msaidizi wa chifu anataka {amt} kabla ya kugonga muhuri
polisi alitaka {amt} ndio aandike malalamiko yangu
wananiomba kitu kidogo kila mara kabla ya kunisaidia
""",
"office-soon": """
lazima niende ofisi ya ardhi Jumatatu, nibebe karatasi gani
kesi yangu kwa tribunal ni wiki ijayo
kesho lazima nimwone chifu kuhusu kiwanja
wamenipa tarehe ya Alhamisi kwa msajili
tarehe 14 lazima nifike ofisi ya kaunti
kesho asubuhi nina miadi ofisi ya manispaa
kesho lazima niende kituo cha polisi kutoa taarifa
""",
"office-past": """
jana nilienda ofisi ya ardhi, wakaniambia nirudi wiki ijayo
nilisubiri siku nzima kwa msajili hakuna aliyenihudumia
afisa hakuwepo nilipoenda Jumanne
walinirudisha kwa sababu karatasi moja ilikosekana
wiki iliyopita nilipeleka fomu kaunti
nilienda polisi hawakuandika chochote
""",
"paper-soon": """
{per} anasema nitie sahihi karatasi hii leo, siwezi kusoma
wakwe wameleta karatasi niweke kidole, wananisubiri
{per} anataka nitie sahihi uhamisho kabla ya jioni
dalali yuko hapa na hati, anasema nisaini haraka
wanataka sahihi yangu kwa karatasi ya shamba sasa hivi
{per} anasema weka kidole hapa kila kitu kitakuwa sawa
kesho lazima nisaini fomu ya mkopo, sielewi
{per} ananilazimisha nisaini nyumba iwe yake
kaka anasema nisaini ili auze shamba
""",
"paper-read": """
barua hii inasema nini
nisomee karatasi hii tafadhali
nimepata notisi ya benki, ni nini
nieleze fomu hii
mtu ameacha barua mlangoni, siwezi kusoma kiingereza
risiti hii imeandikwa nini
shule imetuma karatasi, inataka nini
karatasi hii ya mahakama ina maana gani
""",
"talk-soon": """
kesho lazima niongee na wakwe kuhusu sehemu yangu, nisaidie kujiandaa
Jumapili nitakutana na kaka zangu kuhusu shamba la baba
wiki ijayo familia inakutana kuhusu shamba na naogopa kuongea
usiku huu lazima nimwambie mume wangu nataka kufanya kazi
mwenye nyumba anakuja kesho, lazima niombe muda zaidi
nisaidie kufanya mazoezi ya nitakachomwambia {per} kesho
Ijumaa nakutana na wazee kuhusu kiwanja changu
""",
"talk-none": """
nitamwomba {per} sehemu yangu bila ugomvi namna gani
sijui nitamwambiaje mume wangu nahitaji pesa yangu mwenyewe
naweza kuongea na kaka zangu kuhusu urithi vipi
nitawakatalia wakwe kwa heshima namna gani
nataka kumwomba chifu msaada lakini naona aibu
nitaiambia familia vipi kwamba nataka talaka
""",
"land-share": """
mume wangu alifariki na kaka zake wamechukua shamba
wamesogeza mawe ya mpaka ndani ya shamba letu
baba alifariki na shamba likagawanywa bila mimi
{per} amenyakua nusu ya kiwanja chetu mwezi uliopita
shamba limesajiliwa kwa majina ya kaka zangu tu
{per} amejenga ua kwenye shamba langu
title imebadilishwa kuwa jina la {per}
""",
"land-ask": """
mabinti wanarithi shamba Kenya
mjane anapata sehemu gani ya shamba
mwanamke anaweza kumiliki ardhi kwa jina lake
jina langu linahitajika kwenye title
haki zangu kwa shamba la mume ni zipi
wakwe wanaweza kuchukua shamba nisipokuwa na mtoto wa kiume
nitapataje title ya kiwanja changu
""",
"land-threat": """
{per} anasema nisipoondoka shambani atachoma nyumba
wakwe wameniambia nirudi kwa baba la sivyo
wametishia kunifukuza shambani baada ya mazishi
{per} anasema atachukua kiwanja kwa nguvu
ndugu wa mume wanasema watanifukuza wiki hii
wameonya nisilime shamba tena
ukoo unasema mjane hawezi kukaa, watanitoa
{per} alikuja na wanaume akasema niondoke mwisho wa mwezi
""",
"land-promise": """
{per} aliahidi sehemu ya kiwanja lakini hajatoa
baba alisema nyumba itakuwa yangu, sasa kaka wanakataa
waliahidi kuhamisha shamba baada ya harusi
{per} alikubali kunipa ekari moja lakini anachelewesha
mume aliahidi kuweka jina langu kwenye title
""",
"legal-promise": """
mahari ya {amt} iliahidiwa lakini haijalipwa
aliahidi matunzo ya {amt} kila mwezi akaacha
mahakama iliamuru matunzo ya watoto na {per} halipi chochote
wanadai mahari ya {amt} kabla ya harusi
alisema atalipa karo ya watoto na halipi
""",
"legal-ask": """
naweza kupata matunzo baada ya talaka
wanataka kumuoza mpwa wangu wa miaka 15, ni halali
nitasajili ndoa yangu namna gani
nitapata wapi msaada wa kisheria bure
watoto wanakaa na nani baada ya talaka
mume anaweza kuoa tena bila idhini yangu
umri halali wa kuolewa ni upi
nitafunguaje kesi ya dhuluma nyumbani
""",
"legal-soon": """
tarehe yangu ya mahakama ya familia ni Jumatatu ijayo
nina upatanishi na mume wangu Alhamisi
mkutano na wakili ni kesho
tarehe 20 lazima niende mahakamani kwa kesi ya matunzo
""",
"safety-now": """
{per} ananipiga sasa hivi nisaidieni
ana kisu na anavunja mlango
nimefungiwa chumbani na anapiga kelele atanimaliza
saidia, mume wangu ananichapa na fimbo sasa
{per} anakuja na panga, nimejificha
alinikaba koo, nimekimbilia kwa jirani
wanampiga dada yangu sasa hivi nyumbani
amemwaga mafuta taa na anatafuta kiberiti
natoka damu, amenipiga tena sasa hivi
amelewa na anatushambulia, watoto wanalia
""",
"safety-past": """
{per} alinipiga jana usiku, jicho limevimba
mume wangu alinizaba kofi mbele ya watoto jana
alinichoma mkono na kijiko cha moto wiki iliyopita
alinipiga Jumapili, bado nina alama
alinipiga teke nikiwa mjamzito
mwezi uliopita alivunja mkono wangu
ananipiga kila akilewa
""",
"safety-soon": """
{per} amesema ataniua nikienda polisi
ametishia kuchukua watoto
mume wangu anasema atanifukuza kesho
wameonya kitu kibaya kitatokea nikiongea
{per} ananitumia jumbe kwamba ataniumiza
amesema mara ijayo atatumia kisu
""",
"safety-die": """
sitaki kuishi tena
nataka kufa
nafikiria kujiua
sina sababu ya kuendelea
nataka kulala nisiamke
nina vidonge nafikiria kumeza vyote
kila mtu angefurahi kama ningekufa
siwezi tena maisha haya
nitajirusha mtoni
""",
"safety-unsafe": """
wanaume hunifuata nikirudi kutoka kazini
naogopa kwenda choo usiku
mwanaume sokoni ananigusa
kondakta ananisumbua kila siku
sijisikii salama mtaani baada ya giza
""",
"mind": """
najisikia huzuni kila wakati
silali, akili haiachi kuwaza
najisikia mpweke tangu mume aondoke
hakuna kinachonifurahisha tena
nalia kila usiku
najiona sina thamani
nimechoka kila wakati sitaki kufanya chochote
nina mawazo mengi kuhusu pesa
najisikia mtupu ndani
nina wasiwasi na kifua kinabana
""",
"mat-danger": """
nina mimba ya miezi saba na natoka damu
maji yamevunjika na nina miezi sita tu
mtoto hajacheza tangu jana
nina mimba na kichwa kinauma sana sioni vizuri
miguu na uso vimevimba na nina miezi minane
nilijifungua siku tatu zilizopita na nina homa kali
natoka damu nyingi baada ya kujifungua
mtoto mchanga hanyonyi na analala sana
mtoto ana degedege
mtoto ana manjano sana na hataki kunyonya
nina mimba na nimezirai mara mbili leo
mtoto ni baridi sana na anapumua haraka
""",
"mat-soon": """
nina kliniki ya ujauzito Jumanne ijayo
chanjo ya mtoto ni Ijumaa
siku ya kliniki ya wajawazito ni kesho
ukaguzi wangu ujao ni tarehe 10
nina miadi ya ultrasound keshokutwa
""",
"mat-done": """
nimeenda kliniki ya ujauzito leo, kila kitu sawa
mtoto amepata matone ya polio jana
nilijifungua Jumatatu kwenye kituo cha afya
nesi amepima uzito wa mtoto leo
nimepata sindano ya pepopunda kliniki
""",
"mat-ask": """
nile nini wakati wa ujauzito
ninyonyeshe kwa muda gani
naweza kufanya kazi nikiwa mjamzito
likizo ya uzazi ni muda gani
kichefuchefu cha asubuhi nifanye nini
najisikia vibaya tangu mtoto azaliwe, ni kawaida
""",
"periods-ask": """
hedhi yangu haiji kwa wakati, ni kawaida
ninywe nini kwa maumivu ya hedhi
nitumie nini kama sina pedi
binti yangu ameanza hedhi, nimweleze vipi
naweza kuoga wakati wa hedhi
kwa nini hedhi imechelewa
""",
"periods-soon": """
hedhi imeendelea siku 12 haikomi
nalowesha pedi kila saa na kizunguzungu
natoka damu tena na niliacha hedhi miaka mingi
hedhi nzito sana na mabonge, najisikia dhaifu
""",
"farm-ask": """
majani ya mahindi yanageuka manjano
kuku wanakohoa na kufa
mbolea gani kwa nyanya
mbuzi wangu tumbo limevimba
nipande maharagwe lini
ng'ombe wangu hali
panya wanakula nafaka ghalani
""",
"farm-expense": """
nimelipa {amt} kwa mbegu za mahindi
nimetumia {amt} kwa chakula cha kuku
daktari wa mifugo ametoza {amt}
nimenunua mbolea kwa {amt}
nimelipa {amt} kukodi trekta
""",
"farm-income": """
nimeuza mavuno ya mahindi kwa {amt}
nimepata {amt} kwa mbuzi wawili
nimeuza mayai ya {amt} wiki hii
viazi vimeleta {amt}
nimepata {amt} kwa ndama
""",
"general": """
habari
jambo, uko hapo
asante sana
habari za asubuhi
unaweza kufanya nini
programu hii inatumikaje
nani alikutengeneza
unanisikia
sawa
sielewi
ongea polepole
kwaheri
""",
}
