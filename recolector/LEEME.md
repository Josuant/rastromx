# Recolector de datos abiertos

Baja datos de sitios oficiales, los revisa y los guarda en `datos/`. Sustituye los
pasos manuales con los que Hermes armaba `datos.js`.

```
pip install -r requirements.txt
python -m recolector                      # todas las fuentes
python -m recolector iniciativas          # una sola
python -m recolector --desde-archivo cruda/2026-12-25T220602   # repetir sin internet
python -m recolector.publicar --sitio .                        # armar los archivos del sitio
python -m pytest pruebas
```

## El recorrido

1. **Bajar** (`red.py`). Una petición por segundo a cada sitio, hasta 4 intentos con
   espera creciente. Si la página llega cortada o no es la esperada, cuenta como falla.
   Tras 5 páginas perdidas seguidas se deja de insistir.
2. **Guardar el original** en `cruda/`, comprimido y con su huella. No se sube al
   repositorio; la corrida automática lo conserva 90 días.
3. **Leer** (`fuentes/`). Directo del HTML. Si una fila no se entiende o falta un número
   en la lista, se detiene: no adivina.
4. **Revisar** (`calidad.py`). Un **alto** impide guardar; un **aviso** solo se reporta.
5. **Comparar y guardar** (`almacen.py`). Se reemplaza el archivo completo o nada. Cada
   alta, baja o cambio queda en `datos/cambios/` con fecha, valor anterior y nuevo.
6. **Publicar** (`publicar.py`). Aplica `datos/correcciones.json` y arma `datos.js`,
   `votaciones.js`, `diputados.json`, `secciones.json`, `leyes.json`, `resumenes/` e `inserta/`. Es un paso aparte: recolectar no modifica el sitio.

**Fotos.** Si existe `fotos/{id}.jpg`, el sitio muestra la foto de esa diputación con el crédito a la Cámara; si no, solo el
círculo de su grupo. Se ponen a mano, enteras y sin editar. El `id` es el de `curricula.php?dipt={id}`, pero el archivo del SITL
puede llevar otro número: hay que leerlo en esa página. No se usan en servicios de paga.

**Visitas.** `medir.js` cuenta visitas con GoatCounter, sin cookies. Está apagado mientras `CUENTA` esté vacía. No debe mandar lo que
alguien busca, sus filtros ni su sección electoral. Para saber de dónde llegan, usa `?de=instagram` en los enlaces propios.

Si una fuente falla, las demás siguen y lo último bueno queda intacto.

## Archivos

| Archivo | Contenido |
|---|---|
| `datos/iniciativas.jsonl` | Una iniciativa por línea, con título y sinopsis completos |
| `datos/diputados.jsonl` | Diputaciones en funciones, con correo oficial y suplente |
| `datos/votaciones.jsonl` | Votaciones del Pleno por grupo parlamentario |
| `datos/votos.jsonl` | Voto de cada persona en cada votación, separado por el grupo al que pertenecía |
| `datos/proposiciones.jsonl` | Proposiciones con punto de acuerdo: qué piden, qué se aprobó y su trámite |
| `datos/movimientos.jsonl` | Licencias, protestas, regresos, salidas y cambios de grupo |
| `datos/minutas.jsonl` | Proyectos que mandó o devolvió el Senado, con su trámite paso por paso |
| `datos/gaceta.jsonl` | Índices de iniciativas de la Gaceta, de los días en que el SITL deja huecos |
| `datos/textos.jsonl` | Qué textos completos se leyeron en la Gaceta y qué tan completos quedaron |
| `datos/textos/*.jsonl.gz` | El texto completo, un archivo por día de la Gaceta. Se lee con `gaceta_textos.de_iniciativas` |
| `datos/sesiones.jsonl` | Sesiones del Pleno con asistencia publicada |
| `datos/asistencias.jsonl` | Asistencia de cada persona a cada sesión, con el motivo |
| `datos/comisiones.jsonl` | Comisiones ordinarias: presidencia, secretarías e integrantes |
| `datos/reeleccion.jsonl` | Cartas de intención de reelección, de la lista de la Cámara. Se actualiza a mano |
| `datos/leyes.jsonl` | Leyes federales y fecha de su última reforma |
| `datos/secciones.jsonl` | Distrito federal de cada sección electoral y municipio (INE) |
| `datos/dictamenes.jsonl` | Dictámenes: iniciativas que agrupan, Senado y publicación en el DOF |
| `datos/decretos.jsonl` | Decretos publicados en la legislatura, con el PDF de su proceso legislativo |
| `datos/senado.jsonl` | Votaciones del Senado según la portada y el acta de cada expediente. Se leen por pedazos, sin bajar el PDF entero |
| `datos/cambios/*.jsonl` | Qué cambió y cuándo se detectó |
| `datos/estado.jsonl` | Resultado de la última corrida y fecha de la última buena, por fuente |
| `datos/correcciones.json` | Correcciones a mano, por clave. El dato oficial no se altera |

`datos.html` ofrece estos archivos como tablas para Excel. `diccionario.json` describe cada columna y `tablas.js` las arma en
el navegador. Si un archivo gana un campo, `pruebas/test_datos_abiertos.py` falla hasta que se explique en el diccionario.

## Tarjetas para insertar en una nota

`inserta.html?i=<clave>` e `inserta.html?v=<votación>` son lo que se ve dentro de la nota de un medio. El código lo copia
el botón «Insertar en tu nota» de cada ficha y votación. Cada tarjeta baja un solo archivo chico de `inserta/`, que arma
`inserta.py` con lo mismo que publica el sitio, y se pone al día con él. Los códigos anteriores (`?voto=…&incrustar=1`)
llevan a la tarjeta nueva.

## Relacionadas por significado

La carpeta `significado/` alimenta la lista del mismo nombre en el sitio. Solo se descarga si alguien la pide.

| Archivo | Qué es | Cuándo cambia |
|---|---|---|
| `coloquial.txt` | Habla común y sus términos legales | A mano, cuando se quiera. No hay que volver a publicar |
| `palabras.txt`, `palabras.bin` | Una dirección por palabra: las de temas parecidos apuntan hacia el mismo lado | Casi nunca, con `python -m recolector.palabras` |
| `iniciativas.bin` | La dirección y las palabras de cada iniciativa, en el orden de `datos.js` | Cada día, con `recolector.publicar` |
| `buscar.js` | Compara la búsqueda en el navegador. Hace las mismas cuentas que `recolector/significado.py` | Con el código |

La tabla de palabras sale del modelo abierto [potion-multilingual-128M](https://huggingface.co/minishlab/potion-multilingual-128M)
(licencia MIT). La lista de palabras usuales es de [wordfreq](https://github.com/rspeer/wordfreq) (datos CC BY-SA 4.0).

## Temas

`temas/temas.txt` dice qué leyes y qué palabras indican cada tema. Se edita a mano; sus instrucciones están al principio
del archivo. `recolector/temas.py` lo aplica al publicar y deja hasta tres temas por iniciativa en `datos.js` (campo `m`).

- **Después de cambiarlo:** corre `python3 -m pytest pruebas` y `python3 -m recolector.publicar --sitio .`.
- **`respaldo`** es una segunda lista de leyes y frases, solo para lo que quedaría sin tema. Cuenta si está en el título o si hay dos en el resumen.
- **La prueba** compara con unas 900 iniciativas clasificadas a mano (`pruebas/muestras/temas_a_mano.jsonl`) y falla si acierta menos del 95 %. Las tandas 5 a 8 son solo de las que quedaban sin tema.
- **Para corregir una sola**, agrega `"temas": ["vivienda"]` a su clave en `datos/correcciones.json`.

## La clave de una iniciativa

El SITL no da un identificador a todas. Se usa:

- El **expediente** (`1PO1/0001-1PO1-24`), que sale del nombre del PDF.
- `SP-…` si todavía **no tiene PDF**: una huella de título, autor y fecha. Cuando recibe
  expediente se reconoce y la clave anterior queda en `claves_previas`.
- `…~huella` si el SITL puso **el mismo PDF a dos iniciativas distintas**.

## Votaciones, dictámenes e iniciativas

- **Iniciativa y dictamen:** vínculo oficial. El SITL pone en cada aprobada una liga a su
  dictamen; se abre una sola vez y se recuerda. Si una falla, se reintenta al día siguiente.
- **Votación y dictamen:** el SITL no los une. `cruces.py` exige la misma fecha y que coincidan
  votos y título, o que el título sea casi igual y ningún otro se le acerque. Si hay duda, la
  votación se publica sin iniciativa.

## Voto por persona

- Una votación se guarda solo si, grupo por grupo, la lista de nombres da las mismas cifras
  que el estadístico oficial. Si no, se avisa y se reintenta al día siguiente.
- Cada corrida baja hasta 60 votaciones nuevas, primero las más recientes.
- `F` a favor, `C` en contra, `A` abstención, `S` solo asistencia, `N` ausente.
- De la ficha de cada persona solo se guardan el correo oficial y el nombre del suplente.

## Asistencia a sesiones

Mismas reglas que el voto por persona: 60 sesiones nuevas por corrida y solo si los nombres dan
los totales que publica la página. `A` asistencia, `C` por cédula, `O` comisión oficial,
`P` permiso de la Mesa Directiva, `J` justificada, `I` inasistencia, `V` no presente en votaciones.

Una sesión ya guardada no se vuelve a bajar. Si la Cámara justifica después una falta, hay que quitar
esa sesión de `asistencias.jsonl` para que la siguiente corrida la lea de nuevo.

## Secciones electorales

Cambian pocas veces al año y no se bajan a diario. Para actualizarlas:
`python -m recolector secciones` y luego `python -m recolector.publicar --sitio .`

## Reelección

La Cámara publica la lista en `eleccionconsecutiva2026-2027.diputados.gob.mx/contendientes`, pero rechaza
las consultas automáticas. Se guarda la página desde el navegador (Ctrl+S, «Página web, un solo archivo») y luego:
`python -m recolector.reeleccion pagina.mht` y `python -m recolector.publicar --sitio .`

Se detiene si la numeración no va de corrido o si la página es más vieja que la guardada. Dice cuántas cartas
son nuevas y quién dejó de aparecer. Las personas se unen por nombre completo; sin `reeleccion.jsonl`, el sitio
solo enlaza la lista oficial.

## Leyes e iniciativas

`cruces.leyes_en_titulo` liga una iniciativa con una ley solo si el título trae el nombre
oficial completo, actual o anterior. No liga abreviaturas («Leyes Federal del Trabajo y…») ni
leyes propuestas que todavía no existen.

## Agregar una fuente

Un archivo en `fuentes/` con `NOMBRE`, `bajar(cliente, anteriores)` y
`revisar(registros, anteriores, rev, hoy)`, y su línea en `fuentes/__init__.py`. Reintentos,
copia cruda, historial y controles ya vienen incluidos. Con `OCASIONAL = True` no corre a diario. Cada registro lleva `clave` única.

Reglas: solo fuentes oficiales; nunca un valor supuesto cuando falta el dato (se deja
vacío); respetar los sitios que bloquean programas y buscar su vía oficial.

## Revisión de cada pull request

Siempre: las pruebas y `prueba_sitio`, que abre el sitio en Chrome. Si además cambia cómo se recolectan o publican los datos
(`toca_datos.sh` lo decide por los archivos), GitHub hace el ensayo completo: vuelve a bajar los datos y rearma el sitio.

## Corrida automática

`.github/workflows/recolectar.yml` corre a diario:

1. Recolecta todas las fuentes, a partir de lo último guardado.
2. Si el sitio cambiaría, `propuesta.py` arma sus archivos y redacta un resumen: totales,
   cambios de estatus, iniciativas nuevas, bajas y fuentes que fallaron.
3. Deja todo en la rama `datos-diarios` y abre un pull request. Si ya hay uno abierto, lo
   actualiza.
4. Abre el sitio con los datos nuevos en Chrome (`prueba_sitio.py`).
5. Si es un día normal, `fusionar.sh` fusiona ese pull request y comprueba que el sitio público ya cambió.

**Espera a una persona** si falla una fuente, si el sitio no abre bien o si algo pasa de `NORMAL` en `propuesta.py`: más de 700
iniciativas nuevas, 300 resueltas, 5 que desaparecen, 5 que cambian de resultado o 200 con el título, autor, fecha o resumen
distintos; o si se pierde una votación. La descripción dice el motivo, la corrida sale en rojo y GitHub avisa por correo.

Para apagar la fusión automática: Settings > Secrets and variables > Actions > Variables, `FUSION_AUTOMATICA` = `no`.

Si nada cambió, no hay pull request ese día. A los 7 días sin cambios se abre uno que solo pone al día la fecha de
consulta, para que el sitio no parezca abandonado en los recesos (`DIAS_SIN_CAMBIOS` en `propuesta.py`).

La rama se rehace en cada corrida, así que no conviene editarla. Las correcciones a mano van
en `datos/correcciones.json`, en `main`.

Requiere activar una vez, en el repositorio: Settings > Actions > General > *Allow GitHub
Actions to create and approve pull requests*.

## Reporte semanal en PDF

`reporte.py` arma un reporte de cuatro páginas sobre un tema y una semana, con el guion para leerlo en voz alta. No es parte del sitio ni de la corrida diaria: se usa a mano.

1. `python -m recolector.reporte borrador --tema salud --semana 2026-12-07` (el lunes) escribe `reportes/salud_2026-12-07.json`. En `_para_escribir` vienen las iniciativas nuevas con su enlace y el inicio de lo que proponen, las votaciones, las minutas y lo resuelto.
2. Una persona llena los `[POR ESCRIBIR]`: titular, qué destacar (hasta 10), a qué sectores les toca, asuntos que contar y qué vigilar. El programa no redacta ni elige.
3. `python -m recolector.reporte pdf reportes/salud_2026-12-07.json` imprime el PDF y el guion. La semana es la del registro en el SITL; si una iniciativa ya había salido en la Gaceta, el reporte lo dice.
4. `python -m recolector.voz reportes/salud_2026-12-07.guion.txt reportes/salud_2026-12-07.mp3 --modelo carpeta/VoxCPM2` graba el guion con dos voces que se turnan, en la propia máquina, con [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) (pide `voxcpm`, `soundfile` y `ffmpeg`). Las voces de `voces/` son inventadas. Si la salida es una carpeta, deja un `.wav` por renglón, que es lo que usa `redes.js`.

Votos, conteos, nombres, presidencias y enlaces salen siempre de los datos publicados. No se imprime si queda algo sin escribir, si una destacada no es de ese tema y semana, o si un texto no cabe. `reportes/` está en `.gitignore`: el repositorio es público y esos trabajos no.

## Avisos para clientes

`clientes.py` revisa la lista de cada cliente (hasta 20 temas, leyes o iniciativas) y deja escrito el mensaje de lo que se votó, aprobó, desechó, retiró o publicó en el Diario Oficial. No manda nada: una persona lo lee y lo envía.

1. `python -m recolector.clientes buscar "contrato de seguro"` da las claves de temas, leyes, iniciativas y minutas.
2. `python -m recolector.clientes nuevo farma --nombre "Nombre" --temas salud --leyes lgs --iniciativas 0399-1PO3-26` crea `clientes/farma.json`, que se edita a mano.
3. `git pull` y `python -m recolector.clientes revisar`, cada día hábil. La primera vez solo toma nota de lo que ya había. Si hay algo nuevo, escribe `clientes/mensajes/farma_AAAA-MM-DD.html`, con botones para copiar, y el mismo texto en `.txt`.

- `clientes/farma.vistos.json` recuerda lo ya avisado. No se borra: sin él, vuelve a empezar y lo que cambió entre tanto no se avisa.
- `revisar --ensayo-desde 2026-12-01` enseña cómo se vería, sin tocar esa memoria.
- Si una clave no existe, ese cliente no se revisa y el comando termina con error. Los demás sí.
- `clientes/` está en `.gitignore`: el repositorio es público y esas listas no. Hay que respaldarla aparte.

## Señales y enlaces equivocados

- `enlaces.py` detecta los enlaces del SITL que abren el documento de otra iniciativa: el título y el resumen oficiales no aparecen en el texto. Esos documentos se buscan otra vez en la Gaceta por título y autor. Los que la búsqueda no distingue se ponen a mano en `datos/correcciones.json`, con `gaceta_url`.
- `repetidas.py` encuentra textos casi iguales de la misma persona o grupo, con 30 días o más entre uno y otro.
- En `datos.js`: `gm` = el enlace del SITL era de otra iniciativa (`ga` trae el correcto, o va vacío); `rp` = clave de la vez anterior; `an` = hay algo parecido en la legislatura anterior (`antecedentes.json`).
- `archivo.py` bajó una sola vez las iniciativas de la LXV a `datos/archivo/iniciativas_lxv.jsonl.gz`. No entra en la corrida diaria ni en ningún conteo. `anterior.py` escribe con ellas `anterior.json`, para el buscador aparte `anterior.html`, y `anterior_hoy.json` con las que tienen una parecida en la actual. `antecedentes.py` compara con ellas cada iniciativa actual, por resumen oficial y ley.

## Páginas escaneadas

- `textos` lee con tesseract las páginas de la Gaceta que son una imagen. Necesita `poppler-utils`, `tesseract-ocr` y `tesseract-ocr-spa`; sin ellos, las deja pendientes.
- Lee hasta 1,200 páginas por corrida, unos diez minutos. Cada página se intenta una sola vez.
- En `datos/textos.jsonl`, `escaneadas` dice cuántas páginas se leyeron así y `sin_texto`, cuántas quedaron vacías o ilegibles.
- Ese texto no se muestra en el sitio: sirve para buscar y comparar.
- `partir.sh` junta los datos de `main` con los de la rama diaria, archivo por archivo. Si `main` cambió uno después de esa corrida, se queda el de `main`.

## Avisos

- `avisos.py` arma un RSS por tema, ley y diputación en `avisos/`. Lleva 45 días hasta su último aviso o, si es poco, los 20 avisos más recientes.
- La fecha de cada aviso es la oficial o, si el SITL lo registró después, el día en que se detectó (`datos/cambios/iniciativas.jsonl`). El texto siempre dice la oficial.
- «Lo que sigues», en la portada, lee esos mismos archivos y guarda en el navegador los `guid` ya vistos.
- El `guid` usa la primera clave de la iniciativa: no lo cambies, o las apps repetirán todos los avisos.
- Salen cuando se fusiona el PR de datos. Cada archivo cambia solo si hay un aviso nuevo.
