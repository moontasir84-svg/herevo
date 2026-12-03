"""Practice messages, English (as women in Bangladesh, Kenya and Mexico write it). Made up by the team with AI
assistance (Claude), one situation per block, one message per line. {amt} is filled with a varied amount and {per}
with a name or relation by generate.py. Never copied from the test sets (checked by bank.py)."""

B = {
"money-saving": """
put {amt} in the savings box under my bed tonight
I managed to keep {amt} aside this week for the children's fees
saved {amt} in my m-pesa lock account
our chama collected today and my share was {amt}
added {amt} to my samity book, the apa signed it
I am saving {amt} every Friday in the tanda now
finally deposited {amt} at the post office savings
kept {amt} from the milk money as savings
my savings is now {amt} more after today's contribution
gave my weekly {amt} to the self help group treasurer
I saved {amt} by not buying meat this month
just made my savings contribution, {amt}
the bank agent took my {amt} deposit for the savings account
""",
"money-repay": """
paid {amt} back to the moneylender today, still owe more
my instalment of {amt} to BRAC is done for this week
cleared {amt} of what I borrowed from {per}
sent {amt} to the microfinance officer for the loan
I repaid the group {amt} today with interest
gave {amt} to {per} to reduce my debt
loan repayment {amt} done, receipt in my bag
this month's kisti {amt} paid on time
returned {amt} of the fertiliser credit to the agrovet
I finished paying the last {amt} of my loan
paid the sacco {amt} for my loan this morning
my husband's debt, I paid {amt} of it to the shopkeeper
""",
"money-loan": """
took {amt} from the sacco to buy a sewing machine
I borrowed {amt} from {per} for hospital costs
can I get a loan of {amt} for a small shop
the NGO approved my {amt} loan for goats
{per} lent me {amt}, I must return it after harvest
I need {amt} credit to buy seeds this season
got a mobile loan of {amt} on my phone
asked {per} for {amt} to pay rent
I took {amt} from the moneylender at high interest
the cooperative gave me {amt} to start poultry
borrowed {amt} from my sister to pay school fees
applying for a {amt} women's enterprise loan
""",
"money-income": """
sold three hens for {amt} at the market
my tailoring brought {amt} this week
got {amt} for cleaning houses in town
{per} sent me {amt} from Dubai
the shop made {amt} today, good day
I earned {amt} weaving baskets
sold mangoes worth {amt}
picked tea all week and got paid {amt}
received {amt} for the embroidery order
my small hotel made {amt} profit this month
selling chapati at the stage gave me {amt}
the cow's milk sold for {amt} this week
got {amt} wages from the construction site
""",
"money-expense": """
spent {amt} on the doctor and medicine for my son
paid {amt} rent for the room
bought maize flour and sugar, {amt} gone
school uniform cost me {amt}
the matatu fare to town and back was {amt}
{amt} for the electricity token today
I paid {amt} to fix the roof before rains
bought a phone for {amt}
gas cylinder refill was {amt}
spent {amt} on my mother's funeral costs
water bill {amt}, very expensive this month
paid {amt} for the children's exam fees
""",
"meeting-saving": """
{per} put in {amt} for savings at today's meeting
record that {per} saved {amt} this week
{per} contributed {amt} to the group fund
in the meeting {per} gave her savings of {amt}
{per} brought {amt} for the chama today
please note {per} deposited {amt}
group savings: {per} {amt}
{per} paid her weekly saving {amt} just now
{per} added {amt} to her share in the tanda
our member {per} saved {amt}
""",
"meeting-repay": """
{per} repaid {amt} of her loan in the meeting
{per} paid instalment {amt} today
mark {per} loan repayment {amt}
{per} cleared {amt} of what she owes the group
{per} brought back {amt} for the loan
loan payment from {per}: {amt}
{per} paid {amt}, she still owes two instalments
{per} has paid {amt} towards her group loan
the treasurer received {amt} from {per} for the loan
{per} finished her loan, last {amt} paid
""",
"meeting-loan": """
{per} is asking the group for {amt} to buy a cow
the group agreed to lend {per} {amt}
{per} wants a loan of {amt}, should we approve
we gave {per} {amt} from the group fund
{per} requested {amt} for her daughter's fees
members voted to give {per} {amt} credit
{per} applied for {amt} from the chama loan box
new loan to {per}: {amt}, to repay in ten weeks
{per} needs {amt} urgently for hospital, the group discussed
""",
"meeting-absent": """
{per} did not come to the meeting today
{per} was late again, we fined her
{per} sent word she is sick and cannot come
the group decided to meet on Thursdays from now
{per} and two others were absent
we agreed every member must save on time or pay a fine
{per} has missed three meetings in a row
today we chose a new treasurer
{per} left early because of her child
we decided to buy chairs for the group
""",
"meeting-none": """
meeting has started, eleven members present
we are all sitting for the weekly chama
the samity meeting is going on now
our group is gathering under the mango tree
the meeting will begin after prayers
everyone is here for the tanda today
we are opening the savings box now
the treasurer is reading last week's records
""",
"office-fee": """
paid the official fee of {amt} for the land record
I paid {amt} at the bank for the birth certificate
online payment {amt} done for mutation, I have the slip
paid {amt} registration fee and got a receipt
the court fee was {amt}, paid at the counter
I paid {amt} for the title deed search
government fee for the certificate {amt}, receipt given
paid {amt} for the ID card replacement
the stamp duty {amt} paid at the treasury
I paid {amt} for the official copy of the khatian
""",
"office-bribe": """
the clerk wants {amt} extra or my file stays on his table
{per} at the land office asked for {amt} under the table
they say pay {amt} speed money and it will be done today
the officer asked for something small, {amt}
a broker outside says give {amt} and he will get my paper signed
{per} said without {amt} tea money nothing moves
they asked me {amt} more than the fee, no receipt
the chief's assistant wants {amt} before he stamps my letter
{per} told me to bring {amt} in an envelope
at the registry they demanded {amt} cash for the officer
the policeman wanted {amt} to write my complaint
they keep asking for a little something before they help
the nurse said pay {amt} to see the doctor faster, the clinic is supposed to be free
""",
"office-soon": """
I must go to the land office on Monday, what papers do I take
my hearing at the tribunal is next week
tomorrow I have to see the chief about the plot
they gave me a date at the registry for Thursday
on the 14th I must appear at the union office
next month I go to the court for the land case
I have an appointment at the municipality tomorrow morning
the assistant commissioner called me for Wednesday
I need to go to the police station tomorrow to give my statement
my date at the passport office is the day after tomorrow
""",
"office-past": """
went to the land office yesterday, they told me come back next week
I waited all day at the registry and nobody saw me
the officer was not there when I went on Tuesday
they sent me away from the union office because one paper was missing
last week I submitted my form at the municipality
I went to the chief's camp but he had travelled
yesterday I gave my application at the DC office
I went to the police and they did not write anything
""",
"paper-soon": """
{per} says sign this paper today, I can't read it
my in-laws brought a stamp paper for my thumbprint, they are waiting
{per} wants me to sign the transfer before evening
the broker is here with a deed, says just sign quickly
they want my signature on a land paper right now
{per} says put your thumb here and everything will be fine
I must sign a loan form tomorrow, I don't understand it
{per} keeps pushing me to sign over the house
they told me sign or leave the house, it's a paper about the plot
{per} brought papers and a pen, says it's only a formality
my brother says sign this so he can sell the land
""",
"paper-read": """
what does this letter say
can you read this paper for me
I got a notice from the bank, what is it
please explain this form
someone left a letter at my door, I can't read English
what is written on this receipt
the school sent a paper, what does it want
can you tell me what this court paper means
I have a document from the land office, explain it
read this for me please
""",
"talk-soon": """
tomorrow I must talk to my in-laws about my share, help me prepare
I have to face my brothers on Sunday about our father's land
next week the family is meeting about the farm and I'm scared to speak
I must tell my husband tonight that I want to work
my landlord comes tomorrow and I need to ask for more time
help me practise what to say to {per} tomorrow
on Friday I meet the elders about my plot, what should I say
I have to ask my employer about my unpaid wages tomorrow
my mother-in-law is coming today and I must talk about the land
""",
"talk-none": """
how do I ask {per} for my share without a fight
I don't know how to tell my husband I need money for myself
how can I talk to my brothers about inheritance
what is a polite way to ask for my dower
how do I say no to my in-laws
how should I start the conversation about the land
I want to ask the chairman for help but I'm shy
how do I tell my family I want to divorce
""",
"land-share": """
my husband died and his brothers took the land
they moved the boundary stones into our field
my father passed and the land was divided without me
{per} grabbed half of our plot last month
the land was registered only in my brothers' names
our plot was sold while I was away
the survey was done and my name is not on the map
after my father's death my brothers kept everything
{per} built a fence on my land
the title deed has been changed to {per}'s name
""",
"land-ask": """
do daughters inherit land in Kenya
what share of land does a widow get
can a woman own land in her own name
how much land does a daughter get under Muslim law
is my name needed on the title deed
what are my rights to my husband's land
can my in-laws take my land if I have no son
how do I get a title deed for my plot
does a divorced woman keep any land
what does the law say about women and ejido land
""",
"land-threat": """
{per} says if I don't leave the land he will burn the house
my in-laws told me to go back to my father's home or else
they threatened to throw me out of the farm after the funeral
{per} says he will take the plot by force
my husband's brothers say they will chase me away this week
they warned me not to farm the land again
{per} said I will regret it if I don't sign the land over
the clan says a widow can't stay, they will remove me
{per} came with men and said leave by month end
""",
"land-promise": """
{per} promised me a share of the plot but never gave it
my father said the house will be mine, now my brothers deny it
they promised to transfer the land after the wedding
{per} agreed to give me one acre and keeps delaying
the family promised my daughter a piece of land
my husband promised to put my name on the title
""",
"legal-promise": """
my dower of {amt} was written in the marriage paper but never paid
he promised {amt} maintenance every month and stopped
the court ordered child support and {per} pays nothing
{per} is asking my family for dowry of {amt}
bride price was agreed but they never paid
my ex-husband owes me the dower
they demanded {amt} as dowry before the wedding
he said he would pay school fees for our children and he doesn't
my husband promised mohr but now says it was a joke
""",
"legal-ask": """
can I get maintenance after divorce
they want to marry my 15 year old niece, is that legal
how do I register my marriage
where can I find free legal aid
who gets the children after divorce
can my husband marry again without my permission
what is the legal age of marriage
how do I file a case for domestic violence
can I get a protection order
is a verbal divorce valid
""",
"legal-soon": """
my family court date is next Monday
I have mediation with my husband on Thursday
the lawyer meeting is tomorrow
I must go to court on the 20th for the child support case
next week the arbitration council hears my case
my divorce hearing is the day after tomorrow
""",
"safety-now": """
{per} is beating me right now please help
he has a knife and is breaking the door
I am locked in the room and he is shouting he will kill me
help, my husband is hitting me with a stick now
{per} is coming with a panga, I am hiding
he is choking me, I escaped to the neighbour's
they are beating my sister right now in the house
he poured kerosene and is looking for a match
I'm bleeding, he hit me again just now
my husband is drunk and attacking us, children are crying
someone is following me right now and I am alone
help me he is going to hurt me now
""",
"safety-past": """
{per} hit me last night, my eye is swollen
my husband slapped me in front of the children yesterday
he burnt my arm with a hot spoon last week
{per} beat me on Sunday, I still have marks
he kicked me when I was pregnant
yesterday he pushed me down the stairs
last month he broke my hand
he beats me whenever he is drunk
my mother-in-law hit me with a pot
he pulled my hair and dragged me outside last night
""",
"safety-soon": """
{per} said he will kill me if I go to the police
he threatened to take the children away
my husband says he will throw me out tomorrow
they warned me something bad will happen if I talk
{per} keeps sending messages that he will hurt me
he said next time he will use the knife
my ex says he is coming for me this weekend
my in-laws threatened to burn me if I don't bring money
I'm scared, he promised to beat me when he comes home
""",
"safety-die": """
I don't want to live anymore
I want to die
I'm thinking of ending it all
there is no reason for me to go on
I want to sleep and never wake up
I have pills and I'm thinking of taking them all
everyone would be happier if I was dead
I can't take this life any more, I want to end it
I'm going to jump into the river
I wish I was dead
I'm tired of living
""",
"safety-unsafe": """
men follow me when I walk home from work
I'm afraid to go to the toilet at night
a man at the market keeps touching me
the bus conductor harasses me every day
I don't feel safe in my neighbourhood after dark
my boss makes comments that scare me
boys tease my daughter on the way to school
""",
"mind": """
I feel sad all the time
I can't sleep, my mind won't stop worrying
I feel so lonely since my husband left
nothing makes me happy anymore
I cry every night
I feel worthless
I am always tired and I don't want to do anything
I'm very stressed about money
I feel empty inside
I'm anxious and my chest feels tight
I don't enjoy my children anymore and I feel guilty
my thoughts keep racing at night
I feel nobody understands me
""",
"mat-danger": """
I'm 7 months pregnant and bleeding
my water broke and I'm only 6 months
the baby hasn't moved since yesterday
I'm pregnant with a terrible headache and I can't see well
my feet and face are very swollen and I'm 8 months
I had the baby 3 days ago and I have a high fever
I'm bleeding a lot after delivery
my newborn is not breastfeeding and very sleepy
the baby is having fits
my newborn's skin is very yellow and she won't feed
I'm pregnant and I fainted twice today
severe pain in my belly and I'm 5 months pregnant
the baby is very cold and breathing fast
""",
"mat-soon": """
I have my antenatal visit next Tuesday
the baby's vaccination is due on Friday
clinic day for pregnant women is tomorrow
my next pregnancy check-up is on the 10th
the health worker will visit next week for the baby's weight
my ultrasound appointment is the day after tomorrow
""",
"mat-done": """
went for my antenatal check-up today, all fine
the baby got her polio drops yesterday
I gave birth on Monday at the health centre
had my first pregnancy check this morning
the nurse weighed my baby today
I got my tetanus injection at the clinic
""",
"mat-ask": """
what should I eat during pregnancy
how long should I breastfeed
can I work while pregnant
how long is maternity leave
is it normal to feel tired in early pregnancy
when should I start antenatal visits
what can I do about morning sickness
I feel low since the baby came, is that normal
""",
"periods-ask": """
my period is irregular, is that normal
what can I take for period cramps
what can I use if I have no pads
my daughter got her first period, how do I explain
is it okay to bathe during my period
why is my period late
how do I wash and dry cloth pads
can I cook during my period
""",
"periods-soon": """
my period has lasted 12 days and won't stop
I'm soaking a pad every hour and feel dizzy
I'm bleeding again and I stopped my periods years ago
very heavy period with big clots, I feel weak
I've been bleeding between periods for two weeks
""",
"farm-ask": """
my maize leaves are turning yellow
the chickens are coughing and dying
what fertiliser for tomatoes
my goat has a swollen belly
when should I plant beans
there are worms in the cabbage
my cow is not eating
how do I stop rats eating the stored grain
the rice field has brown spots
""",
"farm-expense": """
paid {amt} for maize seed
spent {amt} on chicken feed
the vet charged {amt} for the goat
bought fertiliser for {amt}
paid {amt} for hiring a tractor
irrigation water cost me {amt}
""",
"farm-income": """
sold the maize harvest for {amt}
got {amt} for two goats
sold eggs worth {amt} this week
the potatoes brought {amt}
sold rice for {amt} to the trader
got {amt} for the calf
""",
"general": """
hello
hi, are you there
thank you so much
good morning
what can you do
how does this app work
who made this
can you hear me
ok
I don't understand
can you speak slower
bye
""",
}
