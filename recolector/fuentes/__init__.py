"""Registro de fuentes. Agregar una = un archivo con NOMBRE, bajar() y revisar()."""
from . import decretos, gaceta, gaceta_textos, ine_secciones, leyes_federales, noticias_expansion, senado_votos, sitl_asistencias, sitl_comisiones, sitl_dictamenes, sitl_diputados, sitl_iniciativas, sitl_minutas, sitl_movimientos, sitl_proposiciones, sitl_sesiones, sitl_votaciones, sitl_votos

FUENTES = {m.NOMBRE: m for m in (sitl_iniciativas, gaceta, gaceta_textos, sitl_diputados, sitl_movimientos, sitl_votaciones, sitl_votos, sitl_minutas, sitl_proposiciones, sitl_sesiones, sitl_asistencias, sitl_dictamenes,
                                   sitl_comisiones, leyes_federales, decretos, senado_votos, ine_secciones, noticias_expansion)}
ACCESORIAS = {n for n, m in FUENTES.items() if getattr(m, "ACCESORIA", False)}
DIARIAS = [n for n, m in FUENTES.items() if not getattr(m, "OCASIONAL", False)]
