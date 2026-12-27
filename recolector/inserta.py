"""Lo que muestran las tarjetas que un medio inserta en su nota (inserta.html).

Cada tarjeta sale de lo mismo que ya publica el sitio: aquí solo se acomoda en archivos chicos, para que una nota no
descargue el sitio entero. Los pasos se dicen como los registra el SITL; lo que no registra no se dibuja como hecho.
"""
import re

MES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
DEL_SENADO = re.compile(r"^Comisiones( unidas)?", re.I)


def fecha(f):
    a, m, d = f.split("-")
    return f"{int(d)} {MES[int(m) - 1]} {a}"


def pasos(f, dic, dictamenes):
    """([[estación, detalle, clase]], qué decir después del estatus). Clases: aqui, no (falta), fin, alto."""
    s, c = f["s"], f["c"]
    presentada = ["Presentada", fecha(f["f"]) if f["f"] else "", ""]
    cuando = fecha(f["sf"]) if f["sf"] else ""
    if s == "Pendiente":
        return ([presentada, ["Comisión", "aquí está", "aqui"], ["Pleno", "", "no"], ["Senado", "", "no"], ["Diario Oficial", "", "no"]],
                f"En {c}." if c else "En comisión.")
    if s != "Aprobada":
        return [presentada, ["Comisión", "", ""], [s, cuando, "alto"]], f"Se turnó a {c}." if c else ""
    if not dic or not dic["x"] and not dic["df"]:
        return [presentada, ["Comisión", "", ""], ["Aprobada", cuando, "aqui"]], "Así aparece en el SITL."
    otro = dictamenes[dic["z"]] if "z" in dic else None      # el Senado la devolvió y se votó otra vez
    fin = otro or dic
    x, sf = fin["x"], fin["sf"] or (fin.get("vs") or {}).get("f", "")
    sf = sf if sf >= fin["f"] else ""
    pleno, falta = ["Pleno", fecha(dic["f"]), ""], ["Diario Oficial", "", "no"]
    if otro or x == "vuelve":
        antes = [presentada, pleno, ["Senado", "la devolvió", ""]]
        if otro:
            antes.append(["Pleno", fecha(otro["f"]), ""])
    else:
        antes = [presentada, ["Comisión", "", ""], pleno]
    if fin["df"]:
        senado = [["Senado", fecha(sf), ""]] if sf and not otro else []
        return antes + senado + [["Diario Oficial", fecha(fin["df"]), "fin"]], f"El decreto se publicó en el Diario Oficial el {fecha(fin['df'])}."
    if x == "senado":
        en = DEL_SENADO.sub(lambda m: m[0].lower(), fin.get("xc", ""))
        # Las comisiones del Senado pueden ser una lista larga: completa está en la ficha
        return (antes + [["Senado", "aquí está", "aqui"], falta],
                f"En el Senado desde el {fecha(fin.get('xf') or fin['f'])}" + (f", en {en}." if en and len(en) <= 60 else "."))
    if x == "camino":
        antes[-1] = [*antes[-1][:2], "aqui"]
        return antes + [["Senado", "", "no"], falta], "Se envió al Senado. El SITL no registra que lo haya recibido."
    if x == "vuelve":
        antes[-1][2] = "aqui"
        return antes + [["Pleno", "", "no"], falta], "El Senado la devolvió a la Cámara" + (f" el {fecha(sf)}." if sf else ".")
    if sf and not otro:
        antes.append(["Senado", fecha(sf), ""])
    antes[-1] = [*antes[-1][:2], "aqui"]
    return antes + [falta], {"ejecutivo": "Pasó al Ejecutivo para publicarse.", "orden": "La Cámara ordenó publicarla."}.get(
        x, "El SITL registra la declaratoria de aprobación.")


def armar(filas, votaciones, clave, natural):
    """{clave de la iniciativa o «v:» y el número de votación: lo que dice su tarjeta}. Las claves viejas también abren."""
    dd, salida, viejas = votaciones["d"], {}, {}
    de = {k: d for d in dd for k in d["i"]}
    for f in filas:
        k = clave(f)
        e, dice = pasos(f, de.get(k), dd)
        x = {"a": natural(f["a"]), "g": f["p"] or re.sub("^Senador.*", "Senado", f["or"]), "t": f["td"], "s": f["s"], "e": e, "q": dice}
        salida[k] = x
        viejas.update({c: {**x, "k": k} for c in f.get("kp", [])})
    for v in votaciones["v"]:
        salida["v:" + v["id"]] = {"f": fecha(v["f"]), "e": v["e"], "t": v["a"], "n": v["t"], "g": v["g"]}
    return {**viejas, **salida}
