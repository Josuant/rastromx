# Correcciones de datos (RastroMX)

Ajustes aplicados en la interfaz porque el dato fuente (SITL) está incompleto o
tiene un error. El dato sin tocar vive en `datos.js`; aquí se documenta cómo la
app lo corrige para mostrarlo.

## 1. Fecha de presentación del Paquete 2027 — 08/09/2026

Las 7 iniciativas del Paquete Económico 2027 presentadas por el Ejecutivo
(Ley de Ingresos, Presupuesto de Egresos, misceláneas fiscal y aduanera, etc.)
traen en `datos.js` la fecha `2026-09-09`. La fecha correcta es **08/09/2026**
(el Ejecutivo entregó el paquete la noche del 8 de septiembre).

Cómo se corrige la presentación (sin tocar el dato fuente):
`index.html` → `esPaquete2027(r)` y `fechaCorregida(r)`: para cualquier
iniciativa con `or === "Ejecutivo"` y `f === "2026-09-08|2026-09-09"` se muestra
`08/09/2026` en la tabla, la ficha, la línea de tiempo y la cita.

## 2. Nombre de la ley para la búsqueda en el DOF y la cita

El SITL formatea los títulos como "Propone Ley de Ingresos de la Federación
para el Ejercicio Fiscal 2027" o "Reforma y adiciona disposiciones de la Ley
Aduanera". Para la búsqueda en el DOF y para la cita se elimina el verbo
inicial ("Propone", "Reforma y adiciona", "Expide", …) y el punto final,
buscando/ citando solo el nombre de la ley. → `nameLey(tit)`.

## 3. Estatus "Aprobada (según SITL)"

El SITL no distingue si la aprobación fue en comisión o en el Pleno. Para no
inventar un dato, la app muestra solo "Aprobada (según SITL)" en la ficha,
sin suponer el lugar de aprobación.

## 4. Orden de resultados

Todas las búsquedas ordenan por relevancia y después por fecha **ascendente**
(del más viejo al más nuevo), incluida la portada (sin búsqueda).