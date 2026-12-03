"""Practice messages, Spanish (Mexico, informal and rural). Made up by the team with AI assistance (Claude), one
situation per block, one message per line. {amt} and {per} are filled by generate.py. Never copied from the test
sets (checked by bank.py)."""

B = {
"money-saving": """
guardé {amt} en la alcancía esta noche
esta semana pude apartar {amt} para las colegiaturas
metí {amt} a mi cuenta de ahorro
hoy en la tanda me tocó poner {amt}
aporté {amt} a la caja de ahorro del grupo
cada viernes ahorro {amt} con las vecinas
deposité {amt} en el banco del bienestar
del dinero de la leche aparté {amt}
le di mis {amt} de ahorro a la tesorera
mi ahorro subió {amt} con lo de hoy
""",
"money-repay": """
le pagué {amt} al prestamista hoy, todavía debo
mi abono de {amt} a Compartamos ya quedó
le bajé {amt} a lo que le debo a {per}
mandé {amt} al asesor del crédito
le pagué al grupo {amt} con intereses
liquidé los últimos {amt} del préstamo
abono semanal de {amt} pagado a tiempo
le devolví {amt} a {per}
le pagué {amt} de fiado a la tienda
""",
"money-loan": """
saqué {amt} de la caja popular para una máquina de coser
le pedí prestados {amt} a {per} para el hospital
me pueden prestar {amt} para poner un puesto
me aprobaron un crédito de {amt} para borregos
{per} me prestó {amt}, se lo regreso en la cosecha
necesito {amt} de crédito para semilla
pedí un préstamo de {amt} en la app del celular
el agiotista me prestó {amt} con interés muy alto
el grupo me dio {amt} para empezar con gallinas
""",
"money-income": """
vendí tres gallinas en {amt} en el tianguis
la costura me dejó {amt} esta semana
me pagaron {amt} por hacer limpieza en casas
{per} me mandó {amt} desde Estados Unidos
hoy la tiendita vendió {amt}
vendí canastas por {amt}
me pagaron {amt} en el corte de café
la leche de la vaca dejó {amt} esta semana
me pagaron {amt} de raya en la obra
vendiendo tortillas saqué {amt}
""",
"money-expense": """
gasté {amt} en el doctor y las medicinas del niño
pagué {amt} de renta
se me fueron {amt} en maíz y azúcar
el uniforme de la escuela me costó {amt}
el pasaje a la ciudad ida y vuelta fue {amt}
pagué {amt} de luz
gasté {amt} en arreglar el techo antes de las lluvias
el gas me costó {amt}
pagué {amt} del velorio de mi mamá
pagué {amt} de inscripción de los niños
""",
"meeting-saving": """
{per} puso {amt} de ahorro en la junta de hoy
apunta que {per} ahorró {amt} esta semana
{per} aportó {amt} al fondo del grupo
{per} trajo {amt} para la caja hoy
ahorro del grupo: {per} {amt}
la socia {per} depositó {amt}
""",
"meeting-repay": """
{per} abonó {amt} de su préstamo en la junta
{per} pagó su abono de {amt} hoy
anota el pago de {per}: {amt}
{per} le bajó {amt} a su deuda con el grupo
la tesorera recibió {amt} de {per} para el préstamo
{per} terminó de pagar, los últimos {amt}
""",
"meeting-loan": """
{per} le pide al grupo {amt} para comprar una vaca
el grupo aceptó prestarle {amt} a {per}
{per} quiere un préstamo de {amt}, lo aprobamos?
le dimos {amt} del fondo a {per}
{per} pidió {amt} para la colegiatura de su hija
las socias votaron darle {amt} a {per}
""",
"meeting-absent": """
{per} no vino a la junta hoy
{per} llegó tarde otra vez, le pusimos multa
{per} mandó decir que está enferma
quedamos en juntarnos los jueves desde ahora
{per} y otras dos faltaron
hoy elegimos nueva tesorera
{per} ya faltó a tres juntas seguidas
""",
"meeting-none": """
ya empezó la junta, somos once
estamos reunidas para la tanda de la semana
nos juntamos bajo el mezquite
la junta empieza después del rosario
la tesorera está leyendo las cuentas de la semana pasada
estamos abriendo la caja de ahorro
""",
"office-fee": """
pagué el derecho oficial de {amt} para el registro del terreno
pagué {amt} en el banco por el acta de nacimiento
hice el pago en línea de {amt}, tengo el comprobante
pagué {amt} de inscripción y me dieron recibo
el pago de derechos fue de {amt}, en ventanilla
pagué {amt} por la constancia del ejido con recibo
pagué {amt} por la reposición de la credencial
""",
"office-bribe": """
el empleado quiere {amt} extra o mi trámite no avanza
{per} del registro me pidió {amt} por debajo del agua
dicen que pague {amt} para que salga hoy
el licenciado me pidió para el refresco, {amt}
un coyote afuera dice que le dé {amt} y me lo firman
{per} dijo que sin {amt} no se mueve nada
me cobraron {amt} más de lo oficial y sin recibo
el secretario del comisariado quiere {amt} antes de sellar
el policía quería {amt} para levantar mi denuncia
siempre piden una mordida antes de ayudarte
""",
"office-soon": """
el lunes tengo que ir al registro agrario, qué papeles llevo
mi audiencia en el tribunal agrario es la próxima semana
mañana tengo que ver al comisario por lo de la parcela
me dieron cita en el registro civil para el jueves
el día 14 tengo que presentarme en la presidencia
mañana temprano tengo cita en el municipio
mañana tengo que ir al ministerio público a declarar
""",
"office-past": """
ayer fui al registro y me dijeron que regrese la otra semana
estuve todo el día esperando y nadie me atendió
el encargado no estaba cuando fui el martes
me regresaron porque me faltaba un papel
la semana pasada entregué mi solicitud en el municipio
fui a la policía y no levantaron nada
""",
"paper-soon": """
{per} dice que firme este papel hoy, no sé leer
mis suegros trajeron un papel para que ponga mi huella, me están esperando
{per} quiere que firme la cesión antes de la tarde
el coyote está aquí con una escritura, dice que firme rápido
quieren mi firma en un papel del terreno ahorita
{per} dice pon tu huella aquí y todo se arregla
mañana tengo que firmar un contrato del préstamo y no le entiendo
{per} me presiona para que le firme la casa
mi hermano dice que firme para que pueda vender el terreno
""",
"paper-read": """
qué dice esta carta
me puede leer este papel por favor
me llegó un aviso del banco, qué es
explíqueme esta forma
alguien dejó una carta en mi puerta, no sé leer
qué dice este recibo
la escuela mandó un papel, qué quiere
qué significa este papel del juzgado
""",
"talk-soon": """
mañana tengo que hablar con mis suegros de mi parte, ayúdeme a prepararme
el domingo voy a ver a mis hermanos por lo del terreno de mi papá
la otra semana se junta la familia por la parcela y me da miedo hablar
hoy en la noche le tengo que decir a mi esposo que quiero trabajar
mañana viene el dueño de la casa y le tengo que pedir más tiempo
ayúdeme a practicar lo que le voy a decir a {per} mañana
el viernes veo al comisariado por mi parcela, qué le digo
""",
"talk-none": """
cómo le pido a {per} mi parte sin pelear
no sé cómo decirle a mi esposo que necesito dinero para mí
cómo hablo con mis hermanos de la herencia
cómo les digo que no a mis suegros sin faltarles
quiero pedirle ayuda al comisario pero me da pena
cómo le digo a mi familia que me quiero divorciar
""",
"land-share": """
mi esposo murió y sus hermanos se quedaron con la parcela
movieron las mojoneras dentro de nuestro terreno
mi papá murió y repartieron la tierra sin mí
{per} se agarró la mitad del terreno el mes pasado
la parcela quedó solo a nombre de mis hermanos
{per} puso una cerca en mi terreno
cambiaron el certificado a nombre de {per}
""",
"land-ask": """
las hijas heredan la parcela ejidal
qué le toca a una viuda del terreno
una mujer puede ser ejidataria
necesito estar en el certificado parcelario
qué derechos tengo sobre la tierra de mi esposo
mis suegros me pueden quitar la tierra si no tengo hijo varón
cómo saco el título de mi solar
""",
"land-threat": """
{per} dice que si no me salgo del terreno me quema la casa
mis suegros me dijeron que me regrese con mi papá o ya verá
amenazaron con sacarme de la parcela después del entierro
{per} dice que me va a quitar el terreno a la fuerza
los hermanos de mi esposo dicen que me corren esta semana
me advirtieron que no vuelva a sembrar
{per} vino con hombres y dijo que me salga a fin de mes
""",
"land-promise": """
{per} me prometió una parte del terreno y nunca me la dio
mi papá dijo que la casa sería mía, ahora mis hermanos lo niegan
prometieron pasarme la parcela después de la boda
{per} quedó en darme una hectárea y nomás me da largas
mi esposo prometió ponerme en el certificado
""",
"legal-promise": """
la pensión de {amt} al mes que prometió ya no la da
el juez ordenó la pensión de los niños y {per} no paga nada
quedó en pagar la escuela de los niños y no paga
mi exesposo me debe la pensión de seis meses
el papá de mi hijo prometió {amt} cada quincena y nada
""",
"legal-ask": """
me toca pensión después del divorcio
quieren casar a mi sobrina de 15 años, eso es legal
cómo registro mi matrimonio
dónde consigo un abogado gratis
con quién se quedan los niños después del divorcio
puede mi esposo casarse otra vez sin mi permiso
cuál es la edad legal para casarse
cómo pongo una denuncia por violencia familiar
puedo pedir una orden de protección
""",
"legal-soon": """
mi cita en el juzgado familiar es el lunes que viene
tengo mediación con mi esposo el jueves
mañana es la cita con la abogada
el día 20 tengo que ir al juzgado por la pensión
""",
"safety-now": """
{per} me está golpeando ahorita ayúdenme
trae un cuchillo y está rompiendo la puerta
estoy encerrada en el cuarto y grita que me va a matar
auxilio, mi esposo me pega con un palo ahorita
{per} viene con un machete, estoy escondida
me apretó el cuello, me escapé con la vecina
están golpeando a mi hermana ahorita en la casa
me echó gasolina y está buscando cerillos
estoy sangrando, me volvió a pegar ahorita
llegó borracho y nos está pegando, los niños lloran
""",
"safety-past": """
{per} me pegó anoche, tengo el ojo hinchado
mi esposo me cacheteó ayer enfrente de los niños
me quemó el brazo con una cuchara caliente la semana pasada
me golpeó el domingo, todavía tengo moretones
me pateó cuando estaba embarazada
el mes pasado me rompió la mano
cada que toma me pega
""",
"safety-soon": """
{per} dijo que me mata si voy a la policía
me amenazó con quitarme a los niños
mi esposo dice que me corre mañana
me advirtieron que algo malo va a pasar si hablo
{per} me manda mensajes de que me va a lastimar
dijo que la próxima vez usa el cuchillo
""",
"safety-die": """
ya no quiero vivir
me quiero morir
estoy pensando en quitarme la vida
no tengo razón para seguir
quiero dormirme y no despertar
tengo pastillas y pienso tomármelas todas
todos estarían mejor si me muero
ya no aguanto esta vida
me voy a aventar al río
""",
"safety-unsafe": """
unos hombres me siguen cuando regreso del trabajo
me da miedo ir al baño de noche
un señor en el mercado me toca
el chofer de la combi me molesta diario
no me siento segura en la colonia después de oscurecer
""",
"mind": """
me siento triste todo el tiempo
no duermo, la cabeza no deja de pensar
me siento muy sola desde que se fue mi esposo
ya nada me da gusto
lloro todas las noches
siento que no valgo nada
estoy cansada siempre y no quiero hacer nada
traigo mucho estrés por el dinero
me siento vacía por dentro
tengo ansiedad y se me aprieta el pecho
""",
"mat-danger": """
tengo 7 meses de embarazo y estoy sangrando
se me rompió la fuente y apenas tengo 6 meses
el bebé no se ha movido desde ayer
estoy embarazada con un dolor de cabeza terrible y veo borroso
se me hincharon mucho los pies y la cara y tengo 8 meses
tuve al bebé hace 3 días y tengo mucha fiebre
estoy sangrando mucho después del parto
el recién nacido no quiere comer y duerme mucho
el bebé está convulsionando
el bebé está muy amarillo y no quiere el pecho
estoy embarazada y me desmayé dos veces hoy
el bebé está muy frío y respira rápido
""",
"mat-soon": """
tengo control prenatal el martes que viene
la vacuna del bebé es el viernes
mañana es el día de embarazadas en el centro de salud
mi próxima revisión es el día 10
tengo cita de ultrasonido pasado mañana
""",
"mat-done": """
hoy fui a mi control prenatal, todo bien
al bebé le pusieron las gotas de polio ayer
di a luz el lunes en el centro de salud
la enfermera pesó a mi bebé hoy
me pusieron la vacuna del tétanos en la clínica
""",
"mat-ask": """
qué debo comer en el embarazo
cuánto tiempo le doy pecho
puedo trabajar embarazada
cuántos días es la incapacidad por maternidad
qué hago para las náuseas
me siento mal desde que nació el bebé, es normal
""",
"periods-ask": """
mi regla no llega a tiempo, es normal
qué tomo para los cólicos
qué uso si no tengo toallas
a mi hija le bajó por primera vez, cómo le explico
me puedo bañar en mis días
por qué se me atrasó la regla
""",
"periods-soon": """
llevo 12 días con la regla y no para
lleno una toalla cada hora y me mareo
estoy sangrando otra vez y ya no reglaba hace años
regla muy abundante con coágulos, me siento débil
""",
"farm-ask": """
las hojas del maíz se están poniendo amarillas
las gallinas tosen y se están muriendo
qué abono le echo al jitomate
mi chiva tiene la panza hinchada
cuándo siembro el frijol
mi vaca no come
las ratas se comen el maíz guardado
""",
"farm-expense": """
pagué {amt} por semilla de maíz
gasté {amt} en alimento para las gallinas
el veterinario cobró {amt}
compré fertilizante por {amt}
pagué {amt} por la renta del tractor
""",
"farm-income": """
vendí la cosecha de maíz en {amt}
me dieron {amt} por dos chivos
vendí huevos por {amt} esta semana
el frijol me dejó {amt}
me dieron {amt} por el becerro
""",
"general": """
hola
buenas, está ahí
muchas gracias
buenos días
qué puede hacer
cómo funciona esto
quién lo hizo
me oye
ok
no entiendo
hable más despacio
adiós
""",
}
