"""Limpieza común a todas las fuentes."""
import re
import unicodedata

MESES = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}


def limpio(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def llano(s):
    """Minúsculas, sin acentos ni signos: para comparar, nunca para mostrar."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def fecha_iso(s):
    """«8-Septiembre-2024» o «8 Septiembre 2024» → 2024-09-08. None si no es fecha válida."""
    m = re.search(r"(\d{1,2})[\s-]+([A-Za-zé]+)[\s-]+(\d{4})", s or "")
    if not m or m[2].lower() not in MESES:
        return None
    d, mes, a = int(m[1]), MESES[m[2].lower()], int(m[3])
    return f"{a}-{mes:02d}-{d:02d}" if 1 <= d <= 31 else None


NOMBRES_PROPIOS = """Cámara de Diputados|Cámara de Senadores|Junta de Coordinación Política|Pleno|Instituto Nacional Electoral|Consejo General
Fiscalía General de la República|Órgano Interno de Control|Poder Judicial de la Federación|Poder Ejecutivo Federal|Plan Nacional de Desarrollo
Constitución Política de los Estados Unidos Mexicanos|Estados Unidos Mexicanos|Conferencia para la Dirección y Programación de los Trabajos Legislativos
Sección Instructora|Secretaría de Hacienda y Crédito Público|Ley de Protección y Defensa al Usuario de Servicios Financieros|Senado de la República|Poder Judicial|Congreso de la Unión|FIFA|Diario Oficial de la Federación
Ley Federal|Ley General|Ley Nacional|Ley Orgánica|Día Nacional|Palacio Legislativo|Ley Federal de los Trabajadores al Servicio del Estado""".replace("\n", "|").split("|")


def aprende_mayusculas(titulos, leyes=()):
    """{palabra: si va con mayúscula}, según cómo la escriben los títulos que no están todos en mayúsculas.

    Los nombres de leyes se apartan antes: «Salud» lleva mayúscula en su ley, no en «servicios de salud».
    """
    fuera, cuenta = re.compile("|".join(map(re.escape, sorted({*NOMBRES_PROPIOS, *leyes}, key=len, reverse=True)))), {}
    for t in titulos:
        if sum(c.isupper() for c in t) > len(t) * 0.3:
            continue
        for p in re.findall(r"[^\W\d_]+", fuera.sub(" ", t))[1:]:
            c = cuenta.setdefault(sin_acentos(p), [0, 0])
            c[p[0].isupper()] += 1
    return {p: may > 9 * mi for p, (mi, may) in cuenta.items() if mi + may >= 2} | {sin_acentos(p): False for n in leyes for p in n.split() if sin_acentos(p) not in cuenta}


def sin_acentos(s):
    """Minúsculas y sin acentos, pero con el mismo número de letras."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in s).lower()


def sin_mayusculas(titulo, leyes=(), palabras=None):
    """Un título escrito TODO EN MAYÚSCULAS, como se escribe normalmente. Solo cambia mayúsculas, nunca palabras.

    `palabras`: lo de aprende_mayusculas. Si nombra personas o trae una palabra que ahí no está, se deja igual:
    puede ser un nombre propio.
    """
    letras = [c for c in titulo if c.isalpha()]
    if len(letras) < 25 or sum(c.isupper() for c in letras) < len(letras) * 0.8 or re.search(r"CIUDADAN[OA]", titulo):
        return titulo
    t = " ".join(p if re.search(r"\d.*[A-Z/]|^[(\"]?(?:[IVXL]{2,}|[VX])\b|^(?:DOF|SITL)\b", p) or re.search(r"^(?:FRACCI[ÓO]N|INCISO|T[ÍI]TULO|APARTADO)$", previo) or p == "A," and previo[:1].isdigit()
                 else p.lower() for previo, p in zip([""] + titulo.split(" "), titulo.split(" ")))
    plano = sin_acentos(t)
    if palabras is not None:
        sueltas = [m for m in re.finditer(r"[^\W\d_]{3,}", t) if m[0].islower()]
        if any(plano[m.start():m.end()] not in palabras for m in sueltas):
            return titulo
        for m in sueltas:
            if palabras[plano[m.start():m.end()]]:
                t = t[:m.start()] + m[0].capitalize() + t[m.end():]
    for nombre in sorted({*NOMBRES_PROPIOS, *leyes}, key=len, reverse=True):
        for m in re.finditer(r"\b" + re.escape(sin_acentos(nombre)) + r"\b", plano):
            trozo = t[m.start():m.end()]
            t = t[:m.start()] + "".join(a.upper() if b.isupper() else a for a, b in zip(trozo, nombre)) + t[m.end():]
    return t[:1].upper() + t[1:]
