"""Registro de fuentes. Agregar una = un archivo con NOMBRE, bajar() y revisar()."""
from . import sitl_dictamenes, sitl_diputados, sitl_iniciativas, sitl_votaciones

FUENTES = {m.NOMBRE: m for m in (sitl_iniciativas, sitl_diputados, sitl_votaciones, sitl_dictamenes)}
