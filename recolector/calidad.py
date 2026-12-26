"""Revisiones antes de guardar. Un «alto» detiene la fuente; un «aviso» solo se reporta."""
from dataclasses import dataclass, field


@dataclass
class Revision:
    altos: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    def exige(self, condicion, mensaje):
        if not condicion:
            self.altos.append(mensaje)

    def avisa(self, condicion, mensaje):
        if not condicion:
            self.avisos.append(mensaje)


def revisar_comun(registros, anteriores, obligatorios, rev, baja_max=0.005, vacios_max=0.0):
    """Sirve para cualquier fuente: claves únicas, campos llenos y nada que se esfume."""
    n = len(registros)
    rev.exige(n > 0, "no se obtuvo ningún registro")
    if not n:
        return rev
    claves = {r["clave"] for r in registros}
    rev.exige(len(claves) == n, f"{n - len(claves)} claves repetidas")
    for campo in obligatorios:
        vacios = sum(1 for r in registros if r.get(campo) in (None, "", []))
        rev.exige(vacios <= (max(2, n * vacios_max) if vacios_max else 0), f"«{campo}» vacío en {vacios} de {n}")
    if anteriores:
        faltan = {r["clave"] for r in anteriores} - claves
        tope = max(3, int(len(anteriores) * baja_max))
        rev.exige(len(faltan) <= tope,
                  f"desaparecieron {len(faltan)} registros que ya se tenían (tope: {tope})")
        rev.avisa(not faltan, f"ya no aparecen en la fuente: {', '.join(sorted(faltan)[:5])}")
    return rev
