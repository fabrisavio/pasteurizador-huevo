# Pasteurizador de ovoproductos: modelo paramétrico de diseño

Una planta de huevo en polvo seca por spray tres productos líquidos: **huevo entero**, **yema** y **clara concentrada** por ultrafiltración. Antes del secador, los tres pasan por el mismo pasteurizador de placas, en campañas distintas. Cada uno empuja el diseño hacia un lado diferente:

| Producto | Caudal (kg/h) | Entra a (°C) | Tratamiento | Lo que complica |
|---|---|---|---|---|
| Huevo entero (HP) | 798 | 10–25 | 60,0 °C × 3,5 min | Más horas de operación al año: domina la energía |
| Yema (YP) | 1083 | 7 | 61,1 °C × 3,5 min | Decenas de veces más viscosa y pseudoplástica: transfiere peor y es la que más Δp hace en las placas |
| Clara concentrada (CP) | 822 | 35 | 56,7 °C × 4,96 min, a pH 9,3 | Es la más sensible al calor. Tras el desazucarado (pH 7) se lleva a pH 9,3 con soda: así alcanza con 56,7 °C, pero empieza a espesar justo ahí y el agua no puede pasar de 59 °C |

**La pregunta:** ¿qué equipo único cumple con los tres, y cómo funciona cada uno adentro de ese equipo?

El modelo responde en dos pasadas. Primero calcula qué necesitaría cada producto por separado. Después arma un equipo donde, en cada sección, manda el producto que más pide. Al final verifica cada producto en ese equipo real, en todo su rango de temperatura de entrada.

```
crudo ─► [regeneración, lado frío] ─► [calentamiento] ─► tubo de retención ─┐
                                          ▲ agua caliente                   │
al secador ◄── [regeneración, lado caliente] ◄─────────────────────────────┘
```

Todos los datos de entrada viven en `config/base.yaml`, cada uno con su fuente. Si cambia un caudal o una temperatura, se cambia ahí y el diseño se recalcula solo.

## Resultados de la configuración base (v1.2.0)

| Elemento | Resultado | Lo gobierna |
|---|---|---|
| Regeneración | 9 placas de 0,15 m² (1,35 m²), 1 paso × 5 canales | Solo yema y clara (el huevo entero va por el bypass). Con los canales mínimos la yema pasaría 1 bar: se agregan canales por paso |
| Calentamiento | 53 placas (7,95 m²), 3 pasos × 9 canales | Yema: el U más bajo (447 W/m²K) y la que más área pide (7,5 m²). Es el arreglo de menos placas que cumple el Δp: 2 pasos × 15 pide 59 y 4 × 7, 55 |
| U en operación | Regeneración 388–570 W/m²K; calentamiento 447–578 W/m²K | Kumar (1984) para placa chevron de 45°; el ensuciamiento de diseño pone el 23–54 % de la resistencia |
| Tubo de retención | DN50 (fijado), 66 m en horquillas: 11 tramos de 5,8 m y 10 curvas de 180°, en dos planos. Sube 2 % continuo: 1,3 m de desnivel. Envolvente 6,1 × 0,33 × 1,5 m. 130 L, Δp 0,09 bar | Clara: 4,96 min (la yema queda casi igual, con 3,5 min y más caudal) |
| Aislación del tubo | Coquilla desmontable de 50 mm en tramos y curvas: pierde hasta 0,75 °C y 1,8 MWh/año | Con las curvas al aire: 1,0 °C y 2,3 MWh/año; las placas de calentamiento no cambian (53) |
| CIP | Placas: 2,9 m³/h para Re ≥ 2150; tubo: 10,6 m³/h a 1,5 m/s | Manda el tubo |
| Llegada al secador | Huevo entero 60,5 °C (bypass); yema 42,5 °C; clara 46,6 °C | La línea (2 min supuestos) le suma al huevo entero ~70 % del tratamiento legal; a yema y clara, 0,2 % |
| Calor del pasteurizador | 112 MWh/año (antes 51); pico de 41,7 kW, unos 77 kg/h de vapor para recalentar el agua, que circula en circuito cerrado | Huevo entero: 93 %. Sube porque ya no se precalienta con su propio producto: es calor que deja de poner el secador (~96 MWh/año de vapor) |

**Qué cambió de v0.5 a v1.** En v0.5 el U era un dato: 756 y 864 W/m²K, del pasteurizador de yema de Gut et al. (2003). Con la correlación y los datos que publica el propio paper, ese U no se reconstruye: sale 2,6 a 3,8 veces menor (`python correr.py --validar`). En v1 cada U sale de los dos coeficientes de película, la pared y el ensuciamiento, para cada producto y cada sección. Sin ensuciamiento, el calentamiento de v1 pide las mismas 27 placas que con el U de Gut: ese U equivalía a un equipo limpio. Con el ensuciamiento de diseño el equipo pasa de 36 a 62 placas: es el supuesto que más mueve el área. Se usan los valores de leche de Lalande et al. (1979), los mismos que usa Gut para la yema, porque hay datos de ensuciamiento más sólidos para leche que para huevo y quedan del lado seguro del diseño. Para volver al cálculo de v0.5 alcanza con `modelo_U: fijo` en la config.

**El huevo entero va caliente al secador (v1.2).** Sin sección de enfriamiento, la regeneración no ahorra energía a nivel de planta: pasa calor del producto que sale al que entra, y ese calor el secador lo vuelve a poner, a 2–3 veces el costo por kW (el aire sale a ~81 °C y se lleva ~40 % del calor, más el ventilador). Por eso el huevo entero, que es el 87 % de las horas, va por un bypass de la regeneración del lado crudo y llega al secador a la T del tubo (60,5 °C); el calentamiento le alcanza con agua a 61,5 °C (tope 63). Yema y clara siguen por la regeneración, con objetivo de 50 °C (antes 45): la línea al atomizador es directa y la espera corta, así que el criterio de espera se aflojó. La clara es la delicada: a 50 °C la línea le suma ~1 % del tratamiento y queda a 6,7 °C de donde empieza a espesar; riesgo moderado desde ~53 °C, alto desde ~55,5 °C. La regeneración queda en 9 placas y el calentamiento sube a 53 (más calor y más agua): el total es el mismo, 62. El ahorro neto (secador menos agua caliente) es del orden de 2–3,6 miles de USD/año.

**El tubo en horquillas (v1.1).** Hasta v1.0 el tubo iba enrollado en espiral; a pedido de los tutores pasa a horquillas: tramos rectos unidos por curvas de 180°, que es la forma habitual. Tres cosas cambian. Primero, se pierde la ayuda de la hélice: en tubo recto la partícula más rápida va al doble de la media (contra 1,71 veces en la hélice), así que en el mismo DN40 el tubo se alarga de 97,5 a 114 m. Las curvas mezclan algo, pero no se cuenta: es el lado seguro. Segundo, CFIA pide que el tubo suba al menos 2 % continuo, curvas incluidas: el desnivel total no puede ser menor que 2 % del largo, se lo arme como se lo arme. Con 114 m serían 2,3 m. Para no gastar más altura que eso, los tramos alternan entre dos planos verticales y cada curva pasa de uno al otro: una hélice aplastada. (La espiral de v1.0 subía 1,6 %, menos de lo que pide CFIA.) Tercero, la aislación: con coquilla a lo largo, el tubo pierde más que con la camisa en bloque, y como el agua caliente trabaja cerca del tope de cada producto, eso cuesta placas de calentamiento. Con DN50 y las curvas también aisladas, la pérdida queda en 0,75 °C y el calentamiento vuelve a 47 placas; con las curvas al aire (5 % del largo, un cuarto de la pérdida) serían 53. Desde v1.2, con el huevo entero por el bypass, el calentamiento queda en 53 placas en los dos casos.

**El tubo no se achica cambiando el diámetro, pero sí se acorta.** En laminar, el volumen lo fijan el caudal, el tiempo y el factor de la partícula más rápida; el DN solo lo reparte entre largo y Δp. Por eso todos los DN dan 130 L. Pero en horquillas el largo es altura (2 % de él), así que el DN pesa. El más chico que cumple el Δp es DN40: 114 m, 19 tramos y 2,3 m de desnivel. Con DN50 quedan 66 m, 11 tramos y 1,3 m, con Δp 0,09 bar y menos pérdida de calor, a cambio de pedir 10,6 m³/h de CIP en vez de 6,1. Se eligió DN50 (`DN_fijo: 50`; vacío vuelve al criterio del DN más chico).

**Validación.** El mismo código reproduce el pasteurizador de yema publicado por Gut et al. (2003), Tabla 7, con diferencias de 0,02 °C o menos en las cinco temperaturas que reporta el paper: la yema a la salida de la regeneración (T2), del calentamiento (T3), del tubo de retención (T4), de la regeneración del lado pasteurizado (T5) y del enfriamiento (T6). Tolerancia: 0,5 °C. Eso valida balances, propiedades y encadenamiento. Las correlaciones de placa se controlan contra valores de referencia (constantes de Kumar y Martin), y el U de Gut no se usa porque no sale de sus propios datos. `python correr.py --validar` muestra las dos tablas.

## Sensibilidad (v1.3)

¿Qué supuesto mueve más el diseño? Cada parámetro incierto va a los extremos de su rango, de a uno, con el resto en la base. Los rangos salen de la literatura y están en `config/sensibilidad.yaml`, cada uno con su fuente. Las decisiones de diseño (DN, Δp máximo, ΔT del agua, aislación) no entran: esas son de la optimización.

![Tornado del área de calentamiento](docs/img/tornado.png)

**El ensuciamiento manda.** Con ±50 % el equipo va de 50 a 72 placas: en el calentamiento de la yema, que fija el área, es el 42 % de la resistencia. Le siguen el cp y el caudal, que mueven el calor a transferir (Q = ṁ·cp·ΔT), y la correlación: con Martin harían falta 8 placas menos, así que Kumar es la opción conservadora.

**La reología casi no mueve el área, aunque es lo más incierto.** Con los datos de Atılgan y Unluturk (2008), el huevo entero sería entre 5,6 y 7,8 veces más viscoso que en el modelo y la clara hasta 3 veces, y el equipo no cambia. La razón está en el régimen: la yema, que gobierna el calentamiento, va a Re ≈ 3. En ese tramo de Kumar, Nu ∝ Re^0,349·Pr^(1/3), y la viscosidad entra en Re y en Pr con exponentes opuestos que casi se cancelan: h ∝ μ^−0,016. Con el doble de viscosidad, el h de la yema baja 1 % y el Δp se duplica. La viscosidad pega en la hidráulica, no en la transferencia. La conductividad sí queda: h ∝ k^(2/3), y por eso k ±10 % mueve el área entre 3 y 4 %.

**Cuánto aguanta el equipo construido.** Con las 62 placas y los 66 m ya instalados, el factor sobre el valor de diseño a partir del cual algo deja de cumplir:

| Supuesto | Aguanta hasta | Qué falla primero |
|---|---|---|
| Viscosidad de la yema, pareja en todo el rango de T | ×1,25 | Δp de la regeneración, lado frío, pasa 1 bar |
| Ensuciamiento del producto en el calentamiento | ×1,29 | la yema necesita agua sobre su tope de 64 °C |
| cp de los tres productos | ×1,12 | tope de agua de la yema |
| Caudal de los tres productos (solo placas) | ×1,12 | tope de agua de la yema |
| Ensuciamiento del producto en la regeneración | ×3,7 | la clara llega al secador sobre 50 °C |
| Viscosidad del huevo entero o de la clara | más de ×20 | nada |

El punto débil es la yema: el tope de agua le deja 0,54 °C de margen y la regeneración está a 0,2 bar del límite de Δp. Pero los desvíos conocidos van para el lado seguro. La reología medida por Atılgan es más viscosa que la de Gut en caliente y menos en frío, y el Δp se hace del lado frío: con ella el equipo cumple. Y el cp que mide Gut para la yema es 17 % más bajo que el de Choi–Okos. El tubo, en cambio, no tiene margen de caudal a propósito: se dimensiona al caudal máximo de la bomba de tiempo, que se precinta (CFIA).

Cada corrida del modelo tarda ~0,1 s: el tornado y los quiebres salen en unos 2 s, así que no hace falta un modelo sustituto.

## Optimización (v1.4)

**Qué se puede decidir.** De la lista inicial quedaron cinco decisiones: bomba de refuerzo sí o no, Δp admitido por corriente, margen de diseño del agua, margen de la regeneración, y yema por la regeneración o por el bypass. Varias candidatas no lo eran:

- Los pasos los elige el propio modelo para cumplir el Δp.
- El ΔT del agua casi no mueve nada: entre 2 y 8 °C el equipo va de 62 a 64 placas con el mismo calor, y solo cambia una bomba de unos cientos de W. La transferencia la limita la punta caliente, donde el agua entra a su tope y el producto sale a menos de 2 °C de ese tope.
- El calor lo fija el producto.

**Restricciones.**

- **Margen hasta el tope de agua ≥ 0,5 °C** en todo el rango de entrada. Es un criterio de operabilidad: cubre más o menos 10 % de caudal o 20 % de ensuciamiento de más, y el ruido del lazo de agua. Con menos margen, el control se queda sin recorrido y el producto termina desviado.
- **Escalera de presiones (PMO, ítem 16p).** En la regeneración, una chapa separa el crudo del pasteurizado. Si la placa se pica, la fuga tiene que ir de lo pasteurizado a lo crudo, por eso el pasteurizado va al menos 1 psi más alto. La bomba de tiempo va después del lado crudo de la regeneración, así que ese lado trabaja en succión. Sin bomba de refuerzo, su Δp se suma al vacío en la entrada de la bomba, que se limita a 0,6 bar (supuesto). Con refuerzo, el pasteurizado necesita contrapresión y la bomba lleva un control de presión diferencial.
- **Robustez.** El equipo construido tiene que seguir cumpliendo, sin rediseñar, con los extremos de la sensibilidad que tocan la regeneración y las propiedades (ensuciamiento de la regeneración ×1,5, cp ×1,1, k ×0,9) y con la reología medida por Atılgan para los tres productos.

**Objetivo: costo anual.** Es la inversión anualizada (10 %, 10 años) más la electricidad de las bombas. La inversión toma 114 USD por placa (precio de reposición) y, si hace falta, la bomba de refuerzo con su control (supuesto: 4000 USD). Cada corrida tarda unos 0,1 s, así que `python correr.py --optimizar` recorre las 320 combinaciones en unos 30 s y no hace falta un optimizador.

| | Placas | Bomba de refuerzo | Inversión (USD) | Costo anual (USD/año) |
|---|---|---|---|---|
| A. Base (v1.3): yema por la regeneración | 9 + 53 = 62 | necesaria | 11.068 | 1.886 |
| B. Yema por la regeneración, sin refuerzo | 21 + 53 = 74 | no | 8.436 | 1.453 |
| **C. Óptimo robusto: yema por el bypass** | **5 + 59 = 64** | **no** | **7.296** | **1.321** |

**La base necesitaba una bomba de refuerzo y no estaba a la vista.** La yema pierde 0,8 bar en el lado crudo de la regeneración. Sumada la línea, son 0,9 bar de vacío en la bomba de tiempo, casi el vacío absoluto. Sin refuerzo, la regeneración tendría que repartir la yema en 12 canales y pasaría de 9 a 21–23 placas (caso B).

**El óptimo saca la yema de la regeneración.** La regeneración queda solo para la clara, que casi no hace Δp: con 5 placas en 1 paso × 3 canales, el crudo no necesita refuerzo. Son 2 placas más que la base, pero sin bomba de refuerzo ni control diferencial: unos 3800 USD menos de inversión y unos 560 USD menos por año. La base solo ganaría si el refuerzo con su control costara menos de 530 USD. Con margen igual, el bypass de la yema empataba en placas con la base, 62 contra 62. Lo que cambió la respuesta fue escribir la restricción de presiones: optimizar sin todas las restricciones da óptimos que no existen.

**La robustez cuesta 2 placas.** La primera versión sin refuerzo, con 3 placas de regeneración, no aguantaba un 50 % más de ensuciamiento: la clara llegaba al secador a 50,8 °C. Con 1 °C de margen en la regeneración (2 placas, unos 230 USD) aguanta todos los escenarios. Admitir 1,5 bar en el agua ahorraría 4 placas más, pero gasta unos 1500 kWh/año más y no aguanta la yema de Atılgan: no conviene.

**Lo que cambia si se adopta C** (no está en el informe del proyecto): el agua caliente pasa de 9,1 a 11,5 m³/h y el pico de vapor de 77 a 99 kg/h, porque ahora el que más calor pide es la yema. La yema llega al secador a 61,6 °C en vez de 42,5, y eso hay que acordarlo con el diseño del secador. El calor del pasteurizador sube 3,6 MWh/año, que el secador deja de poner.

## Letalidad de todo el recorrido (v2)

Hasta v1.4, cada sección de placas era una caja: se conocían sus temperaturas de entrada y salida, y la letalidad se contaba solo en el tubo, a la T legal. La v2 sigue a la partícula más rápida por todo el recorrido: regeneración, calentamiento, tubo, regeneración del lado pasteurizado y línea al secador. En cada punto usa la T real del producto.

- **Perfil en las placas.** En contracorriente, con U y cp constantes en la sección, la diferencia de T entre las corrientes varía exponencialmente a lo largo de la placa. Es la misma ecuación de la que sale ε-NTU, así que el perfil reproduce exactamente las T de entrada y salida de cada sección.
- **Tiempo en el canal.** La partícula más rápida va a (2n+1)/(n+1) veces la velocidad media: 1,5 si el producto es newtoniano.
- **Superficie.** La T de la superficie que toca el producto es la del producto más la caída en su película, U·ΔT/h.

![Recorrido de la partícula más rápida](docs/img/recorrido.png)

| Producto | Legal (tubo a T legal) | Calentamiento | Tubo con su T real | Regeneración y línea | Total |
|---|---|---|---|---|---|
| Huevo entero | 4,0 log | +0,3 | 6,1 | +1,0 | **7,4 log** |
| Yema | 2,2 log | +0,1 | 2,9 | +0,0 | **3,0 log** |
| Clara | 5,8 log | +0,6 | 9,3 | +0,0 | **9,9 log** |

**La letalidad extra no viene de las placas, viene del tubo.** El tubo trabaja más caliente que la T legal por dos razones: el margen de control (0,5 °C) y la pérdida que el calentamiento compensa por adelantado (0,66–0,75 °C). Para el huevo entero, con z = 4,84 °C, eso multiplica por 1,5 lo que hace el tubo: de 4,0 a 6,1 log. Las placas suman entre 0,1 y 0,6 log, porque la partícula pasa 24–48 s en el calentamiento y solo el último tramo está caliente.

**La línea al secador pesa donde no se enfría.** El huevo entero va por el bypass y llega caliente, así que los 2 min de línea le suman 1 log. A la yema y a la clara, que se enfrían en la regeneración, casi nada. Con la yema por el bypass (el caso C de la optimización), la línea le sumaría 0,7 log.

**La yema no llega a 5 log en la partícula más rápida ni contando todo.** Su z es alto (7,31 °C), así que estar un grado arriba de la T legal le rinde poco, y el par legal le da 2,2 log a esa partícula. El diseño se apoya en el par temperatura–tiempo de la norma, como ya avisaba el modelo. Esta conclusión depende del D y del z que derivamos de FSIS.

**Espesamiento.**

| Producto | Empieza a espesar | T máx. del producto | Superficie máx. en el calentamiento | Tiempo por encima |
|---|---|---|---|---|
| Huevo entero | 56 °C | 61,2 °C | 61,4 °C | 12,3 min |
| Clara | 56,7 °C | 57,9 °C | 57,9 °C | 10,3 min |
| Yema | 65 °C | 62,2 °C | 62,9 °C | 0 |

- **El punto más caliente** es la salida del calentamiento y la entrada del tubo. La salida del tubo es la parte más fría, porque el tubo pierde calor.
- **El huevo entero** pasa unos 5 °C por encima de donde empieza a espesar, pero es inevitable: su propia T legal (60 °C) ya está arriba. Por eso importa el Δp del tubo.
- **La clara** es la que menos margen tiene. A pH 9,3 empieza a espesar entre 56,7 y 57,2 °C, justo donde está su T legal: el pH alto deja bajar la temperatura porque la Salmonella resiste menos, pero no sube el espesamiento. Lo que la lleva por encima son el margen de control y la compensación de la pérdida, los mismos 1,2 °C que le dan la letalidad extra. Queda dentro de lo que reportan equipos comerciales (57 °C × 4 min y 58 °C × 7,5 min sin cambios de viscosidad), pero sin margen. En la clara, inocuidad y calidad tiran para lados opuestos.

La norma solo acredita el tubo, con su sensor y su válvula de desvío, así que nada de esto achica el equipo. Lo que mide es cuánto margen real de inocuidad queda por encima del mínimo legal y dónde se calienta de más el producto. En la misma línea, Michalski et al. (1999) midieron más de 9 D en un pasteurizador de placas piloto para productos en los que las curvas de laboratorio anticipaban menos.

## Cómo correrlo

Requiere Python 3.10 o superior.

```bash
python -m venv .venv
source .venv/Scripts/activate     # Windows (Git Bash). En Mac/Linux: source .venv/bin/activate
pip install -e ".[dev]"

pytest                            # 132 tests, incluida la validación
python correr.py                  # diseña con config/base.yaml → resultados/reporte.md y recorrido.md
python correr.py --validar        # compara con Gut et al. (2003)
python correr.py --sensibilidad   # tornado y quiebres → resultados/sensibilidad.md y tornado.png
python correr.py --optimizar      # recorre las decisiones (~30 s) → resultados/optimizacion.md
```

Para probar otro caso (otro caudal, otro largo de tramo, otro DN, el tubo en espiral…), copiá la configuración base, editá la copia y corré esa:

```bash
cp config/base.yaml config/mi_caso.yaml
python correr.py config/mi_caso.yaml
```

El reporte separa **alertas** (algo no cumple: hay que actuar) de **avisos** (supuestos, extrapolaciones y datos que necesitan otros equipos).

## Estructura

```
config/
  base.yaml                 inputs del diseño, con fuentes
  validacion_gut2003.yaml   caso publicado para validar
  sensibilidad.yaml         rangos de los supuestos inciertos, con fuentes
  optimizacion.yaml         restricciones, costos, escenarios de robustez y decisiones a recorrer
src/pasteurizador/
  propiedades.py            Choi–Okos (térmicas), reología medida por producto (y Atılgan como alternativa), agua IAPWS-IF97
  cinetica.py               modelo D–z: logaritmos logrados
  holding.py                tubo de retención: Metzner–Reed, partícula más rápida, horquillas o espiral, elección de DN
  aislacion.py              pérdida de calor del tubo: coquilla (con o sin las curvas) o camisa en bloque
  dimensiones.py            paquete de placas y bastidor, para el plano
  seccion_phe.py            una sección de placas en contracorriente (ε-NTU), diseño y verificación
  placas.py                 placa chevron: h (Kumar, Martin), Δp de canales y puertos, U, caudal de CIP
  pasteurizador.py          las dos pasadas: diseño por producto, equipo único, verificación
  validacion.py             encadena las secciones del caso de Gut
  perfil.py                 v2: perfil axial en las placas y letalidad de todo el recorrido
  sensibilidad.py           tornado (rediseño) y puntos de quiebre (equipo construido)
  presiones.py              escalera de presiones: vacío en la bomba de tiempo y pasteurizado sobre crudo (PMO)
  optimizacion.py           recorre las decisiones y elige el menor costo anual que cumple y aguanta
  reporte.py                reporte en Markdown y tablas CSV
tests/                      balances, límites físicos, validación, sensibilidad, optimización
docs/
  img/tornado.png           figura de la sensibilidad
  img/recorrido.png         figura de la v2
  pseudocodigo.md           el diseño del modelo, paso a paso
  justificacion_clara.tex   por qué la clara va a pH 9,3 con soda, listo para el informe
  fuentes.bib               todas las fuentes, listas para LaTeX
correr.py                   punto de entrada
```

## Hoja de ruta

| Versión | Qué agrega | Estado |
|---|---|---|
| v0 | U fijo por sección, tres productos, diseño y verificación, tubo con Metzner–Reed, validación | Hecho (0.1.0) |
| v0.2 | Tubo enrollado en espiral: fricción por curvatura, Re crítico corrido | Hecho (0.2.0) |
| v0.3 | Partícula más rápida en la hélice con valor de literatura, recorrido de T del producto en consola y reporte, validación explicada | Hecho (0.3.0) |
| v0.4 | Pérdida del tubo calculada con la aislación (coquilla o camisa en bloque) y comparada, margen de control sobre la T legal, factor de seguridad en el Δp del tubo | Hecho (0.4.0) |
| v0.5 | Clara a pH 9,3 con soda y 56,7 °C × 4,96 min (FSIS, Tabla III.A); aviso de espesamiento por producto; pH en el reporte. Cierre de v0 | Hecho (0.5.0) |
| v1 | U por correlación de placa chevron (Kumar 1984; Martin 1996 de contraste) para cada producto y sección, arreglo de pasos elegido por Δp, Δp en placas, chequeo de CIP, chequeo del U de Gut | Hecho (1.0.0) |
| v1.1 | Tubo en horquillas con subida de 2 % (CFIA) y curvas por Hooper (1981); coquilla con o sin las curvas; dimensiones para el plano; DN fijable; comparación de un producto contra el agua | Hecho (1.1.0) |
| v1.2 | Bypass de la regeneración por producto (huevo entero), objetivos de 50 °C para yema y clara, tratamiento que suma la línea al secador, canales extra por paso cuando el Δp no da | Hecho (1.2.0) |
| v1.3 | Sensibilidad: tornado de 10 supuestos con rangos de literatura, puntos de quiebre del equipo construido, reología de Atılgan como alternativa, multiplicadores de propiedades en la config | Hecho (1.3.0) |
| v1.4 | Optimización del costo anual: Δp por tipo de corriente, escalera de presiones (PMO), margen de agua y de regeneración, escenarios de robustez, bomba de refuerzo y bypass de la yema | Hecho (1.4.0) |
| v2 | Perfil axial en las placas, T de superficie y letalidad acumulada de la partícula más rápida en todo el recorrido (placas, tubo con su T real y línea) | Hecho (2.0.0) |

## Supuestos y límites

- **Placa típica, no de catálogo:** 0,15 m², 0,20 m de ancho, b = 3 mm, chevron de 45°, φ = 1,17, puertos de 50 mm. A 45° coinciden las dos convenciones de ángulo que circulan en la literatura.
- **Correlación de Kumar (1984)** para h y fricción, con las constantes que reproducen Kakaç et al. (2012). Martin (1996) se informa como contraste, pero está ajustada para Re ≥ 200 y los productos andan por Re 1–70.
- **Ensuciamiento de diseño:** 3·10⁻⁴ m²K/W por lado de producto en regeneración, 9·10⁻⁴ en calentamiento (leche, Lalande et al., 1979) y 3,4·10⁻⁵ en el agua caliente (Marriott, 1971), todos vía Gut et al. (2003). Pesa entre 23 y 54 % de la resistencia: sin él, el equipo pasa de 62 a 36 placas. Se eligieron los de leche porque hay datos más sólidos que para huevo y quedan del lado seguro.
- **Yema y huevo entero en el canal:** viscosidad generalizada de Delplace y Leuliet (1995) con los parámetros de placas paralelas, como Gut. El canal chevron no es un par de placas paralelas: es una aproximación.
- **Arreglo:** mismos pasos y canales de los dos lados, en contracorriente, tratado como contracorriente pura (en Gut, ese modelo difiere ≤ 0,8 °C del distribuido). Δp máximo de 1 bar por sección y por corriente.
- **CIP de placas:** Re ≥ 2150 en los canales (el caudal mínimo efectivo de Galiński et al., 2025, trasladado como Re) con la solución a 70 °C.
- **Tubo en transición** (2100 < Re < 4000 en recto; en espiral, la banda se corre hacia arriba): se diseña con el factor laminar de la partícula más rápida, que es el lado seguro.
- **Horquillas:** partícula más rápida como en tubo recto (las curvas mezclan algo y no se cuenta). Curvas DIN 11852 (R = 70 mm en DN50, 60 mm en DN40); si los tubos aislados no entran a 2R entre planos, la curva lleva un niple. Δp de curvas por el método 2-K de Hooper (1981), pensado para newtonianos, con el Re de Metzner–Reed. Subida mínima 2 %, curvas incluidas (CFIA). Largo máximo de tramo 6 m (largo de fabricación de los tubos).
- **Espiral (alternativa):** las correcciones de fricción de White (1929) e Ito (1959) y el t_min/t_medio = 0,586 son resultados para newtonianos. El diámetro de la hélice (1 m) es un supuesto.
- **Aislación:** lana mineral de 50 mm, k = 0,040 W/m·K, sala a 20 °C. Las curvas al aire pierden como caño pelado (h = 10 W/m²K, sin la película interna: lado seguro), con 50 mm sin aislar a cada lado de la curva para la abrazadera (solo si las curvas no se aíslan). En la camisa en bloque (solo espiral) se supone el aire interior a la T del producto.
- **Dimensiones del bastidor:** las da el proveedor. Se toma de referencia un bastidor comercial con la misma placa (Alfa Laval M6: 0,92 × 0,32 m, 0,52–1,43 m de largo); el paquete de placas sí sale del modelo.
- **Margen de control:** el control trabaja 0,5 °C sobre la T legal (supuesto: el doble de la histéresis mínima de la válvula de desvío).
- **Línea al secador:** directa, 2 min de espera (supuesto, a confirmar con el diseño del secador). Lo que suma se mide con la z de la Salmonella de cada producto como sustituto del daño de calidad: no hay cinética de pérdida de funcionalidad.
- **Bypass:** del lado crudo; el pasteurizado pasa por la regeneración sin nada del otro lado (no se modela su pequeña pérdida ahí). Cada recorrido necesita su verificación de tiempo de retención y su CIP.
- **Δp del tubo con factor 1,4:** cubre la mayor diferencia de K de la yema entre la ecuación y la tabla de Gut et al. (2003).
- **Letalidad (v2):** U y cp constantes en cada sección para el perfil; en los canales, la partícula más rápida como entre placas paralelas (el chevron mezcla: es el lado seguro); en el tubo, la T baja lineal con el largo; las conexiones entre secciones no se cuentan. La norma acredita solo el tubo a la T legal.
- **Reologías extrapoladas** a la temperatura de retención en los tres productos. El reporte lo avisa.
- **Espesamiento:** huevo entero (desde 56 °C) y clara a pH 9 (desde 56,7 °C) pasan por el tubo arriba de la T donde empiezan a espesar. Las reologías medidas no llegan ahí: el Δp real del tubo puede ser algo mayor. El reporte lo avisa.
- **Clara a pH 9,3:** la forma de la viscosidad con T es la de Scalzo para clara a pH 7; se supone igual a pH 9,3. El sodio de la soda (~0,4 g/kg) no se agrega a la composición de Choi–Okos.
- **Sensibilidad de a un parámetro:** el tornado no ve interacciones entre supuestos (eso es lo que haría Sobol). Los factores de viscosidad de los quiebres son parejos en T; la alternativa de Atılgan, en cambio, sigue su propia variación con T. Sus muestras son nativas y se midieron a γ̇ bajos: es una cota, no la reología de diseño.
- **Optimización:** precios de placa (reposición) y de la bomba de refuerzo (supuesto) como costos marginales; el bastidor y el resto del equipo se suponen iguales en todos los casos. El vacío que admite la bomba de tiempo (0,6 bar) es un supuesto: la conclusión se mantiene salvo que admitiera 0,9 bar, que es casi el vacío absoluto. La escalera de presiones es de escalones, no un cálculo de cañerías.
- **Desvíos del RBN declarados:** la clara se pasteuriza a 56,7 °C × 4,96 min y no a 60 °C × 3,5 min (15.2.11), y lleva soda, que no está en la lista de aditivos para huevo. La justificación está en `docs/justificacion_clara.tex`.

## Fuentes

Las claves entre corchetes en `config/base.yaml` remiten a `docs/fuentes.bib`. Las principales: FSIS (2026) y el Reglamento Bromatológico Nacional para los pares T–t; Choi y Okos (1986) para propiedades térmicas; Kumar (1984) vía Kakaç et al. (2012) y Martin (1996) para las placas, con Delplace y Leuliet (1995) vía Gut et al. (2003) para los fluidos ley de potencia; Galiński et al. (2025) para el Δp de puertos y el CIP; Gut et al. (2003), León Munguía, Thapon y Scalzo et al. (1970) para reología, con Atılgan y Unluturk (2008) como alternativa en la sensibilidad; Metzner y Reed (1955) para el tubo; Ruthven (1971), Trivedi y Vasudeva (1974) y Gutierrez et al. (2010) para la partícula más rápida en la hélice; Hooper (1981) para las curvas y el catálogo DIN de Alfa Laval para sus radios; la PMO de la FDA (ítem 16p) y la guía HTST de Oregon para la presión en la regeneración; Michalski et al. (1999) para la letalidad de un pasteurizador de placas real; Zoro para el precio de la placa; FSIS (2026, Tabla III.A) y el manual AEB para la clara a pH 9,3; Health Canada (2013), 21 CFR 184.1763 y el Codex GSFA para la soda como regulador de pH; CFIA para la operación del tubo de retención (bomba de tiempo, válvula de desvío, aislación desmontable, subida de 2 %).

---

Proyecto Industrial de Ingeniería Química, Facultad de Ingeniería, Udelar (2026): *Producción de huevo en polvo y valorización de la cáscara*.

El código y la redacción se desarrollaron con asistencia de Claude (Anthropic). Las decisiones de diseño, los supuestos y la revisión de los resultados son del autor, junto con el grupo del proyecto y sus tutores.
