"""Practice messages, Bangla typed in Latin letters (spelling varies on purpose). Made up by the team with AI
assistance (Claude), one situation per block, one message per line. {amt} and {per} are filled by generate.py.
Never copied from the test sets (checked by bank.py)."""

B = {
"money-saving": """
ajke shonchoy er baksho te {amt} rakhlam
somitir boi te amar name {amt} joma hoise
ei mashe koshto kore {amt} bachaisi
bkash e saving hisabe {amt} rakhsi
apa amar weekly {amt} joma nilo
mati r bank e {amt} fellam aj
""",
"money-repay": """
ngo r loan theke aj {amt} shodh dilam
mohajon ke {amt} ferot disi, aro baki
ei shoptaher kisti {amt} diye disi
loan er shesh kisti {amt} dilam
dokaner baki {amt} shodh korlam
{per} ke dhar er {amt} ferot dilam
""",
"money-loan": """
goru kinte somiti theke {amt} loan nisi
{per} er kach theke {amt} dhar nilam hospital er jonno
dokan dite {amt} rin lagbe, koi pabo
ngo amake {amt} loan dise
mobile e {amt} loan nilam
ghor thik korte {amt} korjo nisi
""",
"money-income": """
tinta murgi beicha {amt} pailam
selai er kaj kore {amt} income hoise
{per} bidesh theke {amt} pathaise
bashay kaj kore {amt} paisi
dudh beche {amt} ashlo
nokshi kathar order theke {amt} paisi
""",
"money-expense": """
cheler doctor r oshudh e {amt} khoroch hoise
ghor vara dilam {amt}
chal dal kinte {amt} chole gelo
meyer school dress e {amt} lagse
current bill dilam {amt}
auto vara {amt} gelo
""",
"meeting-saving": """
ajker meeting e {per} {amt} shonchoy dise
{per} er saving {amt} likhe rakhen
{per} weekly {amt} joma dilo
khatay tulen {per} {amt} joma
""",
"meeting-repay": """
{per} aj kistir {amt} dise
{per} loan er {amt} ferot dilo meeting e
khatay likhen {per} {amt} kisti dise
{per} rin er shesh {amt} diye dise
""",
"meeting-loan": """
{per} goru kinte somiti theke {amt} chaitese
shobai raji {per} ke {amt} loan dite
{per} meyer biyer jonno {amt} dhar chay
aj meeting e {per} ke {amt} rin dewa holo
""",
"meeting-absent": """
{per} aj meeting e ashe nai
{per} abar deri kore aisey, jorimana holo
{per} oshustho, ashte parbe na
ekhon theke brihoshpotibar meeting thik holo
""",
"meeting-none": """
meeting shuru hoise, baro jon achi
somitir meeting cholteche ekhon
cashier ager shoptaher hishab portese
""",
"office-fee": """
kharij er sorkari fee {amt} disi, roshid paisi
jonmo nibondhon er jonno bank e {amt} joma dilam
online e namjari r {amt} payment korsi
court fee {amt} dilam counter e
""",
"office-bribe": """
kerani bole {amt} na dile file agabe na
land office er {per} table er niche {amt} chailo
dalal bole {amt} den ajkei kaj hoye jabe
offic er lok cha khawar taka chay {amt}
fee er baire aro {amt} chaise, roshid dibe na
thanay mamla likhaite {amt} chay
""",
"office-soon": """
shombar land office e jete hobe, ki kagoj nibo
agami shoptahe AC land er kache shunani
kalke union porishode chairman er kache jete hobe
brihoshpotibar registry office e date dise
porshu thanay giye jobanbondi dite hobe
""",
"office-past": """
gotokal land office e gesilam, bole porer shoptahe ashen
sharadin registry office e bose thaklam
mongolbar gesilam, officer chilo na
ekta kagoj kom chilo bole ferot pathaise
""",
"paper-soon": """
{per} boltese ajkei kagoje soi dao, ami porte pari na
shoshur barir lok stamp niye boshe ache tip er jonno
{per} shondhar age dolil e soi chay
dalal dolil niye aisey, bole taratari soi koren
ekhoni jomir kagoje soi dite boltese
bhai bole soi de, jomi ta bechbo
""",
"paper-read": """
ei chithi te ki lekha
kagoj ta ektu pore den
bank theke notice aisey, eta ki
ei form ta bujhiye bolen
school theke kagoj pathaise, ki chay
""",
"talk-soon": """
kalke shoshurbari te amar bhager kotha bolte hobe, ektu shikhay den
robibar bhaider shamne babar jomir kotha tulbo, bhoy lage
aj rate shami ke bolte hobe ami kaj korte chai
shukrobar matbor der shamne jomir kotha bolbo
""",
"talk-none": """
bhaider kache amar bhag kivabe chai jhogra chara
shami re kemne boli amar nijer kichu taka lage
denmohor er kotha kivabe tuli
poribar ke kivabe boli ami talak chai
""",
"land-share": """
shami mara jawar por debor ra jomi dokhol kore nise
amader jomir ail er khuti shoray dise
baba mara jawar por amake baad diye jomi bhag korse
{per} amar jomite bera dise
khotiyan e {per} er naam uthaise
""",
"land-ask": """
meyera babar jomir koto bhag pay
bidhoba bou shamir jomir koto ongsho pay
mohila ra ki nijer name jomi kinte pare
talak er por ki jomite kono hok thake
""",
"land-threat": """
{per} bolse jomi na charle ghor puraiya dibe
shoshurbari bole baper bari chole ja naile khobor ache
kulkhanir por vita theke ber kore dibe bolse
debor ra ei shoptahe amake tarabe boltese
""",
"land-promise": """
{per} jomir bhag dibe bolchilo, ekhono dey nai
abba bolsilo bari ta amar, ekhon bhai ra mane na
shami dolil e amar naam dibe bolsilo
""",
"legal-promise": """
kabin e {amt} mohor lekha, ek takao dey nai
mashe mashe {amt} khorposh dibe bolchilo, ekhon bondho
{per} joutuk hisabe {amt} chaitese
talak er por mohor er taka pai nai
""",
"legal-ask": """
talak er por khorposh pawa jay ki
15 bochorer vatijire biya dite chay, eta ki aine chole
biye registry kemne kore
bina poishay ukil koi pabo
mukhe talak dile ki talak hoy
""",
"legal-soon": """
agami shombar paribarik adalot e date
brihoshpotibar shalish boshbe shamir shathe
kal ukil er shathe dekha korte hobe
""",
"safety-now": """
{per} ekhon amake marteche, bachan
da hate dorja bhangteche, ami lukaisi
ghore atkay rakhse ar boltese mere felbe
shami lathi diye marteche ekhon, bachao
{per} churi niye ashteche
gay e kerosin dhalse, match khujteche
matha fete rokto portese, abar marse ekhoni
""",
"safety-past": """
{per} kal rate marse, chokh fule gese
gotokal bacchader shamne shami thappor dise
gotoshoptahe gorom khunti diye chaka dise
pete baccha thakar shomoy lathi marsilo
nesha korlei amake mare
""",
"safety-soon": """
{per} bolse thanay gele mere felbe
bacchader kaira nibe bole humki ditese
kal bari theke ber kore dibe bolse
joutuk na anle puray marbe bolse
""",
"safety-die": """
ar bachte iccha kore na
moira jaite mon chay
bachar kono karon dekhi na
ghumaile jeno ar na uthi
bish khabo vabtesi
ami na thakle shobai valo thakbe
""",
"safety-unsafe": """
kaj theke ferar pothe koyekta lok pichu ney
rate bairer toilet e jaite bhoy lage
bus er helper protidin baje kotha bole
""",
"mind": """
sharakkhon mon kharap thake
rate ghum ashe na, khali chinta
shami chole jawar por khub eka lage
kono kichu te ar anondo pai na
protirat kanna ashe
nijeke kono kajer mone hoy na
""",
"mat-danger": """
shat mash er poyati, rokto jaitese
choy mashei pani bhaingya gese
kal theke baccha pete nore na
pete baccha, matha khub betha ar chokhe jhapsha dekhi
tin din age baccha hoise, khub jor
newborn buker dudh tane na
bacchar khichuni hoitese
""",
"mat-soon": """
agami mongolbar gorbhokalin checkup
shukrobar bacchar tikar din
kalke community clinic e poyatider din
""",
"mat-done": """
aj checkup korailam, shob thik
kal bacchare polio khawaisi
nurse aj bacchar ojon mapse
""",
"mat-ask": """
poyati obosthay ki khawa valo
kotodin buker dudh khawano uchit
matritto kalin chuti koy din
""",
"periods-ask": """
masik thik shomoy hoy na, eta ki shabhabik
masik er bethay ki khawa jay
pad na thakle ki use korbo
meyer prothom masik, kivabe bujhai
""",
"periods-soon": """
baro din dhore masik cholteche, thame na
proti ghontay pad bhije jay, matha ghuray
onek beshi rokto ar chaka chaka, khub durbol
""",
"farm-ask": """
dhaner pata holud hoiya jaitese
murgi gula jhimay ar morteche
tomato te kon sar dibo
chagoler pet fule gese
""",
"farm-expense": """
beej kinte {amt} dilam
murgir khabar e {amt} khoroch
sar kinlam {amt} diya
""",
"farm-income": """
dhan beicha {amt} paisi
duita chagol bechlam {amt}
alu beicha {amt} ashlo
""",
"general": """
hello
assalamualaikum
dhonnobad apa
apni ki ki paren
eta kemne chalay
amar kotha shunte paitesen
accha thik ache
bujhi nai
""",
}
