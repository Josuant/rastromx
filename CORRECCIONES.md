# Correcciones de datos (RastroMX)

Ajustes aplicados porque el dato fuente (SITL) está incompleto o tiene un error.
Aquí se documenta cómo la app lo corrige para mostrarlo.

## 1. Fecha de presentación del Paquete 2027 — 08/09/2026

Las 7 iniciativas del Paquete Económico 2027 presentadas por el Ejecutivo
(Ley de Ingresos, Presupuesto de Egresos, misceláneas fiscal y aduanera, etc.)
traían en `datos.js` la fecha `2026-09-09`. La fecha correcta es **08/09/2026**
(el Ejecutivo entregó el paquete la noche del 8 de septiembre).

El dato ya fue **corregido directamente en la fuente** (`datos.js`, campo `f`
= `2026-09-08` para las 7), por lo que tabla, ficha, cita, historia, CSV y
filtros leen siempre una sola fecha, la de la fuente.

## 2. Nombre de la ley para la búsqueda en el DOF y la cita

El SITL formatea los títulos como "Propone Ley de Ingresos de la Federación
para el Ejercicio Fiscal 2027" o "Reforma y adiciona disposiciones de la Ley
Aduanera". Para la búsqueda en el DOF y para la cita se elimina el verbo
inicial ("Propone", "Reforma y adiciona", "Expide", …) y el punto final,
buscando/ citando solo el nombre de la ley. → `nameLey(tit)`.

La cita usa una cláusula de acción ("que reforma el artículo 4o…") en lugar de
"sobre el artículo 4o", y el nombre del autor en orden natural (nombres
primero) cuando el SITL lo guarda como "APELLIDO APELLIDO NOMBRE NOMBRE"
(4-5 palabras de persona); las entidades/colectivos y apellidos compuestos se
dejan tal cual. → `citaAccion(r)` y `nombreNatural(a)`.

## 3. Estatus "Aprobada (según SITL)"

El SITL no distingue si la aprobación fue en comisión o en el Pleno. Para no
inventar un dato, la app muestra solo "Aprobada (según SITL)" en la ficha,
sin suponer el lugar de aprobación.

## 4. Orden de resultados

- Sin búsqueda (portada): los más recientes primero (fecha descendente).
- Con búsqueda: por relevancia (y desempate por fecha más reciente).
- El texto del contador ("ordenado …") y la metodología dicen siempre el
  orden real aplicado: "los más recientes primero" o "por relevancia".

## 5. Enlace a la Gaceta

Solo se muestra el botón "Publicación en Gaceta" cuando `ga` apunta a un PDF
real de `gaceta.diputados.gob.mx`. Si apunta a la portada del SITL (u otro
enlace sin PDF de Gaceta), se escribe "sin liga a Gaceta" sin enlazar. La
nota "fecha de Gaceta por verificar" solo aparece cuando la fecha del PDF de
la Gaceta no coincide con la fecha de presentación.

## 6. Expediente con año de 4 dígitos

Dos registros traían el año con 4 dígitos (`0259-1PO1-2024`, `0258-1PO1-2024`).
Se corrigen en la fuente a `0259-1PO1-24` / `0258-1PO1-24` (mismo formato que
el resto de la base, año de 2 dígitos).

## 7. Títulos, comisiones y autores completos

La base traía textos recortados. Se completaron desde el SITL (consulta del
25-dic-2026): 6,055 títulos oficiales (`t`), 2,666 títulos mostrados (`td`), 157
comisiones y 12 autores. No cambian el número de iniciativas, estatus ni fechas.

## 8. Cita

Usa el título oficial tal como aparece en el SITL ("con proyecto de decreto por
el que se reforman…") en lugar de una frase armada. Sustituye lo dicho en el
punto 2 sobre la cláusula de acción. → `citaAccion(r)`.

## 9. Búsqueda por palabras

Antes se buscaban pedazos de texto: "IVA" encontraba "iniciativa". Ahora se
buscan palabras, en singular o plural; las de hasta 3 letras, completas. Entre
comillas, la frase exacta. Las siglas también buscan el nombre oficial, y se
puede buscar por expediente. → `terminos(q)` y `SIGLAS`.

## 10. Base completa: 9,363 iniciativas

Desde la consulta del 25-dic-2026, `datos.js` se arma con el recolector. Entran
969 iniciativas: 496 presentadas hasta el 9 de diciembre que la base anterior
descartaba (sin PDF, o con el mismo PDF que otra) y 473 posteriores.

- Las que el SITL publica sin PDF aparecen como "Sin expediente todavía". Su
  cita lo dice, y no se supone el periodo legislativo.
- La fecha de consulta sale de los datos (`DATOS_INFO.corte`).
- Los enlaces a la Gaceta que traían la dirección repetida quedaron limpios. Los
  que apuntaban a la portada del SITL se muestran como "Sin liga a Gaceta".

## 11. Enlaces, «Qué cambió» y «Congeladora»

- **Enlaces.** La dirección de la página guarda búsqueda, filtros, vista y ficha. La
  ficha se identifica por expediente o, si no tiene, por la clave del recolector (`k`);
  las claves anteriores (`kp`) siguen funcionando cuando recibe expediente.
- **Qué cambió.** Agrupa por semana (lunes a domingo) según la fecha oficial de
  presentación (`f`) o de resolución (`sf`), no la fecha en que se detectó.
- **Congeladora.** Pendientes en el SITL presentadas más de un año antes de la consulta.
  El porcentaje compara contra todas las presentadas antes de esa misma fecha.
- **Fecha del estatus** (`sf`). En 5 de 1,201 resueltas queda vacía: 2 no la traen en el
  SITL y en 3 es anterior a la presentación. Esas no aparecen como resueltas en «Qué cambió».

## 12. Resumen oficial, votaciones y camino hasta el DOF

- **Resumen oficial.** Es la sinopsis del SITL, sin editar. No participa en la búsqueda.
- **Votaciones.** Son sobre dictámenes, no sobre iniciativas: la ficha avisa cuando el
  dictamen reúne varias. Las que no se pueden ligar con certeza se muestran sin iniciativa.
- **Senado y DOF.** Fechas y enlace del listado de dictámenes del SITL. En un dictamen la
  fecha del DOF es anterior a la votación (error de captura) y no se muestra.

## 13. Personas, comisiones y distritos

- **Tu diputado.** La sección o el municipio se convierten en distrito con el catálogo del
  INE. La sección escrita no se guarda ni se manda a ningún lado.
- **Ausencias.** «Ausente» y «solo asistencia» entre las votaciones en que la persona estaba
  en funciones. Se rotulan «sin votar» (ver sección 16).
- **Distinto a su grupo.** Votó en otro sentido que más de la mitad de quienes votaron en su
  grupo. No cuentan ausencias, independientes, empates ni grupos con menos de 3 votos. Se usa
  el grupo que tenía el día de la votación.
- **Iniciativas de una persona.** Las que el SITL registra a su nombre como proponente. No
  incluye aquellas a las que se sumó.
- **Reelección.** El sitio enlaza la lista oficial de la Cámara; no la copia.

## 14. Leyes

- La última reforma y los enlaces son del catálogo de leyes federales de la Cámara.
- Una iniciativa aparece en una ley si su título trae el nombre completo. Las que dicen
  «diversas leyes» o las abrevian no aparecen.
- Hay dos leyes llamadas «Ley de Amnistía»: las iniciativas se ligan a la más reciente (2020).

## 15. Balance

- Por legislatura, año legislativo o periodo ordinario de sesiones, según las fechas de votación
  y de presentación.
- **Diputación típica** es la mediana. No se dibuja a quien tuvo menos de 10 votaciones en el
  periodo ni a quien no tiene grupo.
- **Sin iniciativas** cuenta solo a quien estaba en funciones en el periodo.
- **Votos distintos** se compara por proporción de cada grupo, porque los grupos no son del
  mismo tamaño.
- **Aprobadas** y **resueltas** son las del periodo, con su estatus a la fecha de consulta.
- Cada gráfica se descarga como imagen con fuente, periodo y fecha.

## 16. Asistencia a sesiones (corrige una advertencia equivocada)

El sitio decía que el SITL no aclara si una ausencia fue justificada. Eso solo es cierto en las
listas de votación: la asistencia a sesiones se publica aparte y sí trae el motivo.

- **Sin votar** (antes «ausencias»): votaciones en que el SITL registra a la persona «Ausente» o
  «solo asistencia». Las cifras no cambiaron; cambió el nombre.
- **Los días que no votó:** se busca la asistencia de esa persona a las sesiones de la misma
  fecha. Con una sola falta ese día, cuenta como falta; si no, con un permiso, comisión oficial o
  justificación, cuenta como justificada; si asistió a todas, como asistencia. El SITL no dice
  en qué sesión fue cada votación, por eso se compara por día.
- **Faltas sin justificar:** «inasistencia» y «no presente en votaciones».
- La Cámara publica la asistencia con meses de retraso; lo que falta se muestra como no publicado.

## 17. Exhortos

- Son las proposiciones con punto de acuerdo turnadas a comisión. Vista, conteo y CSV propios:
  nunca se suman a las iniciativas.
- Solo se guardan si la lista tiene tantas como el total del cuadro estadístico del SITL.
- Incluyen las de senadores presentadas en la Comisión Permanente, rotuladas como tales.
- El SITL no les da número: el enlace de cada una sale de su título, proponente y fecha. Si el
  SITL corrige alguno de esos datos, su enlace cambia.

## 18. Licencias y cambios de grupo

- Salen de los movimientos que publica la Cámara. Solo se guardan si los nombres dan los cinco
  totales de su cuadro oficial.
- El SITL repite una licencia en dos periodos (31/08/2025): el sitio la muestra una vez, por eso
  dice 89 licencias y el cuadro oficial 90. En los datos se conservan ambas.
- Dos movimientos no traen fecha: aparecen como «Sin fecha» y solo en «Toda la legislatura».
- «Como suplente de…» sale de la columna de suplentes de las licencias, solo si no hay duda.

## 19. Vista previa de enlaces y tarjetas

- WhatsApp, X y otras apps no ejecutan el sitio: solo leen la página del enlace. Por eso cada
  iniciativa, votación, diputación y ley tiene una página mínima (`i/`, `v/`, `d/`, `l/`) con su
  título y descripción, que al abrirse lleva a la ficha. Los enlaces de antes siguen sirviendo.
- Esas páginas no dicen el estatus ni porcentajes: las apps guardan la vista previa y quedaría vieja.
- La imagen de la vista previa (`vista-previa.png`) es la misma para todas.
- Si una clave cambia, la página vieja se conserva. Los exhortos usan la vista previa general.
- Las tarjetas de persona y de votación se dibujan en el navegador con los datos de la ficha.

## 20. Minutas del Senado y enlaces a la Gaceta

- **Minutas:** 164 proyectos que el Senado mandó (142) o devolvió (22). El total, las devueltas, las
  aprobadas (58) y las pendientes (106) cuadran con el cuadro oficial; si un día no cuadran, no se guardan.
  Van aparte y nunca se suman a las iniciativas.
- **Gaceta:** el SITL deja 802 iniciativas sin enlace. Se ubicaron 737 en los índices de la Gaceta por
  título y autor. En la ficha se dice que el enlace lo pusimos nosotros. Si hay duda, no se enlaza.
- **Comprobación:** en 3,063 iniciativas que el SITL sí enlaza, la unión da el mismo enlace en 3,029. En los
  otros 34 casos el título al que lleva el SITL se parece menos que el nuestro. El enlace del SITL no se cambia.
- **PDF:** los 937 que faltan son cuadros comparativos que hace la Cámara; no están en la Gaceta. De esas
  iniciativas, 904 ya tienen el texto completo en la Gaceta y 33 siguen sin ningún documento.

## 21. Revisión externa del 26/12/2026

- **Títulos mostrados** (`td`): 340 salían mal armados («Propone declara el…», «Adiciona les.»). Ahora se
  quita la fórmula de arranque y no se agrega ningún verbo. El título oficial (`t`) no cambia.
- **Nombres:** en 55 personas no se sabía dónde terminan los apellidos («Salinas Claudia Ruiz Massieu»). Se
  toma del correo oficial, que empieza con el nombre de pila (`NOMBRES` en `datos.js`).
- **Expedientes repetidos:** el SITL usa 26 números en más de un registro. No se juntan, para que el total siga
  siendo el oficial. La ficha avisa y enlaza los otros registros.
- **Filtro «Partido u origen»:** incluye también Congresos locales, Senado, Ejecutivo, varios grupos,
  independientes y ciudadanos (468 iniciativas). Filtrar por partido da lo mismo que antes.
- **Metodología** pasa a `metodologia.html`, con glosario y secciones que se pueden enlazar.
- La nota «Fecha de Gaceta por verificar» se cambió por las dos fechas: la Gaceta suele publicar antes de la
  fecha de presentación que registra el SITL.

## 22. Accesibilidad y ayudas en pantalla (26/12/2026)

Segundo repaso de las dos revisiones externas. No cambia datos, conteos, filtros ni orden.

- **Gráfica por partido**: sus cifras también se pueden ver en una tabla, útil con teclado o lector de pantalla y para copiarlas.
- **Términos**: SITL, expediente, DOF y dictamen se explican al tocarlos, con enlace al glosario.
- **Iniciativas sin expediente**: la ficha explica que el SITL suele tardar en publicarlo.
- **Teclado y lector de pantalla**: enlace «Saltar a los resultados», aviso del número de resultados al buscar, encabezado cuando no hay resultados y nombres completos en los botones de la gráfica.
- **Celular**: «Limpiar todo» cierra los filtros; el menú se desvanece en la orilla cuando hay más secciones; las barras por semana y los enlaces son más fáciles de tocar (se dibujan 14 semanas en lugar de 16).
- **«Qué cambió»**: la fecha de cada fila dice «Presentada», y se avisa cuando es la semana más reciente.
- **Exportar CSV**: mientras carga muestra «…» y no «0».

## 23. Relacionadas por significado (26/12/2026)

- **Lista nueva y aparte**: con «Buscar por significado» aparecen hasta 20 iniciativas del mismo tema, aunque usen otras palabras. No cambia los resultados, su conteo, su orden ni el CSV. Respeta los demás filtros y no repite lo que ya salió.
- **Con qué compara**: título, resumen y texto oficiales, más un diccionario público del habla común (`significado/coloquial.txt`). La pantalla dice qué términos añadió el diccionario.
- **Prueba**: 70 búsquedas escritas como habla la gente, calificadas a mano. Con 30 se eligió el método; en las otras 40, 36 traen al menos una iniciativa útil entre las 5 primeras. Sin el diccionario eran 30.
- **Límite**: el diccionario se escribió conociendo las 70 búsquedas, y todo es del mismo autor. Con búsquedas reales el acierto puede ser menor.
- **Corrección**: sin resultados, «Exportar CSV» vuelve a decir 0. Desde la sección 22 se quedaba en «…».

## 24. Clasificación por tema (26/12/2026)

- **Dato nuevo, propio y no oficial**: cada iniciativa lleva hasta tres de 25 temas (campo `m` en `datos.js`). Los demás campos no cambian.
- **Cómo se asigna**: reglas públicas de leyes y palabras (`temas/temas.txt`) sobre el título y el resumen oficiales. Si no alcanzan, queda «Sin clasificar» (678 de 9,363).
- **En el sitio**: filtro «Tema», vista «Temas» y los temas en cada ficha, siempre rotulados. Sin usar el filtro, el conteo y el orden son los de antes.
- **CSV**: se agrega al final la columna `temas_rastromx`.
- **Prueba**: 480 iniciativas al azar clasificadas a mano. En las últimas 120, con las reglas ya cerradas, da tema a 112 y acierta en 110. Encuentra unos 6 de cada 10 temas secundarios.
- **Límite**: las reglas y la clasificación a mano son del mismo autor. Las cifras por tema son aproximadas.

## 25. Enlaces equivocados a la Gaceta y «Señales» (26/12/2026)

- **Enlaces corregidos**: en 48 iniciativas, el enlace del SITL abre el documento de otra. En 35 ya se enlaza el correcto, revisado uno por uno. En 13 no se encontró: se quita el enlace y la ficha lo avisa.
- **Enlaces nuevos**: otras 3 iniciativas que no tenían documento ya lo tienen.
- **Vista nueva, «Señales»**, con dos listas:
  - *Dictámenes por rapidez*: días entre la iniciativa más antigua y la aprobación en la Cámara. De 136, 20 se aprobaron en 14 días o menos. Los 21 trámites internos, monedas y conmemoraciones van aparte.
  - *Presentadas otra vez*: 195 iniciativas con un texto casi igual al de otra anterior de la misma persona o grupo. En 149, la anterior sigue pendiente.
- **En la ficha**: un recuadro lleva a la vez anterior o a las siguientes. Los renglones de los recuadros ya abren la ficha; antes no respondían.
- **Datos**: en `datos.js` se agregan los campos `gm` y `rp`, y cambian `ga` y `gx` en esas iniciativas. No cambian los conteos, los filtros ni el orden.
- **Límites**: solo se comparan textos legibles, así que puede haber más enlaces equivocados y más repetidas.
- **Páginas escaneadas** (26/12/2026): un programa ya lee las iniciativas publicadas como imagen. Con esos textos, revisado a mano:
  - Los enlaces equivocados pasan de 48 a 58: 7 más corregidos y 3 más con aviso. Otra iniciativa sin documento ya lo tiene.
  - Las presentadas otra vez pasan de 195 a 205; en 152, la anterior sigue pendiente.
  - «Relacionadas por significado» también las toma en cuenta. Ese texto trae errores y no se muestra en el sitio.
  - Un resumen oficial de menos de 5 palabras ya no basta para descartar un enlace.

## 26. Tercera auditoría externa (26/12/2026)

No cambia conteos, filtros ni orden.

- **Enlaces**: al tocar una búsqueda de ejemplo, la dirección cambia al momento y «Atrás» la quita.
- **«Qué cambió» y Balance**: cada barra lleva su número. El Balance aclara que cuenta también las ausencias con permiso.
- **Votaciones**: cada una dice cuántas personas no votaron.
- **«Quiénes insisten»** ahora es «Quiénes presentan más», con el partido escrito.
- **Comisiones**: se explica por qué aquí hay 51 y en el filtro 45: 6 no han recibido iniciativas.
- **Leyes**: se dice y se enlaza de dónde salen las fechas de reforma.
- **Textos**: singular en «1 dictamen», nombres de comisión completos en la Congeladora, buscador del Balance con lo que sí busca y «Independiente» en lugar de «Dip. sin Partido» en Exhortos (también en su CSV).

## 27. Las secciones, en cuatro grupos (26/12/2026)

Las 12 pestañas se agrupan en Iniciativas, Diputados, Otros asuntos y Señales.
Al elegir un grupo se abre su primera sección y las demás quedan en una segunda
fila. No cambia ninguna sección, cifra ni enlace: `?vista=…` funciona igual.

## 28. Avisos (26/12/2026)

- **Botón «Seguir»** en cada tema, ley y diputación: da un enlace RSS, sin correo ni registro.
- **Qué avisa**: iniciativas nuevas, aprobadas, desechadas y retiradas; en las diputaciones, también sus votos por día y sus licencias.
- **Archivos nuevos** en `avisos/`, que se rehacen con cada actualización. Un aviso no se repite aunque cambie la clave de la iniciativa.
- No cambian datos, conteos, filtros ni orden.

## 29. La actualización diaria se fusiona sola (26/12/2026)

- **En un día normal**, los datos nuevos se publican sin esperar a nadie, después de revisar las cifras y abrir el sitio en Chrome.
- **Espera a una persona** si falla una fuente, si el sitio no abre bien o si hay cambios fuera de lo común. El pull request dice por qué. Los límites están en `recolector/LEEME.md`.
- **Avisos**: cada archivo cambia solo cuando hay algo nuevo; antes habría cambiado cada día.

## 30. Quiénes entregaron carta para reelegirse (27/12/2026)

- **Ficha de cada diputación**: dice si entregó carta y cuándo, con la fecha de la lista de la Cámara.
- **Tu diputado**: filtro «Reelección» y dos columnas al final del CSV.
- **Balance**: cuántas cartas por grupo, y cómo votaron y qué presentaron quienes la entregaron y quienes no aparecen.
- Mientras el plazo siga abierto (vence el 3 de enero de 2027), se marca como información preliminar.
- La lista se actualiza a mano con `recolector/reeleccion.py`, porque la Cámara rechaza la consulta automática.
- No cambian los datos, conteos, filtros ni orden que ya había.

## 31. Tarjetas de reelección por estado (27/12/2026)

- «Compártelo» abre con una tarjeta de reelección, para todo el país y para cada estado: cuántas de sus diputaciones en funciones entregaron carta, por grupo. No cambia ningún conteo: son los mismos de Balance, separados por entidad.
- Su imagen es vertical (4:5). Lleva los nombres de quienes entregaron carta si son 28 o menos; si son más, las cifras por grupo.
- Las 32 vistas previas de los enlaces por estado seguían en rosa. Pasan a negro, como el resto del sitio.

## 32. Página de datos abiertos (27/12/2026)

- `datos.html` ofrece 15 tablas para Excel, con qué trae cada columna, cómo se unen y cómo citarlas.
- Se arman en el navegador con los mismos archivos de `datos/`. No hay copias que puedan quedar atrasadas.
- La tabla de iniciativas aplica las correcciones de `datos/correcciones.json` y dice en cuáles filas. El archivo original no cambia.
- No cambian los datos, conteos, filtros ni orden que ya había.

## 33. Grandes cambios con votos divididos (27/12/2026)

- **Votaciones**: botón «más divididas», con las votaciones en lo general de cambios a la Constitución, leyes nuevas, ingresos y presupuesto en que al menos 1 de cada 5 votos fue contrario al resultado. Hoy son 32 de 326.
- **Ficha de cada diputación**: cómo votó en ellas; primero, cuando votó distinto a su grupo o no votó. Si no estaba en funciones, se dice y no cuenta como falta.
- La regla está en `recolector/divididas.py` y en Metodología. Se aplica sola en cada actualización; `votaciones.js` solo gana el campo `k` en esas votaciones.
- No cambian los datos, conteos, filtros ni orden que ya había.

## 34. Mapa para buscadores (27/12/2026)

- Google lee hasta 2 MB de cada archivo y la lista de iniciativas pesa casi 9: no alcanzaba a ver ninguna. No existía tampoco un mapa del sitio.
- **Páginas de cada enlace** (`i/`, `v/`, `d/`, `e/`, `l/`, `m/`): ahora muestran los datos principales y un botón a la ficha completa. Antes solo pasaban de largo. Los botones de compartir agregan `#abrir` y siguen llevando directo al sitio.
- **`sitemap.xml`** y `mapas/`, `robots.txt` e **`indice.html`**. Se generan en cada actualización; la fecha de cada página es la del último cambio oficial, no la de consulta.
- No cambian los datos, conteos, filtros ni orden.

## 35. Títulos tapados en «Últimos movimientos» (27/12/2026)

- Desde la 33, los títulos de esa lista en la portada salían detrás de un recuadro blanco: el estilo de los cuadros de voto usaba el mismo nombre. Se cambió el nombre y hay una prueba para que no se repita.
- Solo era la vista; los datos siempre estuvieron bien.

## 36. Portada y ficha de diputaciones más claras (27/12/2026)

- Portada: cuatro accesos (Diputados, Iniciativas, Votaciones, Señales) y «¿Hasta dónde llega una iniciativa?», con las presentadas, aprobadas y publicadas. Usa los mismos conteos que ya daban la lista y Señales.
- Ficha de diputación en tres partes: Resumen, Actividad y Fuentes. No se quitó nada; cambió el orden.
- Nuevo: «Su recorrido, mes a mes», con tabla equivalente, y «De dónde sale cada dato», con la fecha de cada fuente.
- En el recorrido, los tramos en funciones salen de las votaciones en que contaba y de las licencias y regresos registrados.
- Menú: Inicio, Diputados, Iniciativas, Votaciones, Señales y Más (antes «Otros asuntos»). En celular va fijo abajo, con Señales dentro de Más.
- Portada: título «Sigue las decisiones que mueven a México», buscador grande y «¿Quién te representa?» debajo. Suben los últimos movimientos; se agrega «De dónde salen los datos».

## 37. Ficha de iniciativa en tres partes (27/12/2026)

- Resumen, Recorrido y Documentos, con menú fijo, como la ficha de diputación. No se quitó información; cambió el orden.
- Nuevo: «En qué va», con el último paso registrado y solo las estaciones que constan. Las frases son fijas por estatus, iguales para todas.
- Los documentos quedan en una lista: iniciativa, cuadro comparativo, dictamen, votación y Diario Oficial. Si falta uno, se dice.
- Portada en celular: las tarjetas de «Compártelo» se estiraban hasta la altura de la de reelección. Ahora esa va sola arriba y las demás se deslizan con su propia altura.

## 38. Autores comparados con la Gaceta (29/12/2026)

- Se comparó el autor del SITL con el texto de la Gaceta en 7,927 iniciativas. Las otras 842 a nombre de una persona no tienen texto que se pueda comparar.
- **Corrección**: en 20, el texto lo firma otra persona. En 7 de ellas el SITL ponía a quien es suplente (Noemí Anaya por Sandra Anaya, Antonio Mejía por Ulises Mejía). Se muestra a quien firma en la Gaceta.
- **Corrección**: 4 enlaces del SITL abrían el documento de otra iniciativa. Una ya lleva al correcto; en las otras 3 se quitó.
- No se tocó cuando el texto lo firma un grupo entero: no nombra a la persona del registro, pero tampoco la contradice.
- Todo está en `datos/correcciones.json`; los datos originales no cambian. Ahí, `"gaceta_url": ""` quita un enlace equivocado.
