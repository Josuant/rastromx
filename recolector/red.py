"""Descarga: un solo lugar para reintentos, ritmo, validación y copia cruda.

Cada fuente pide páginas por aquí y nunca abre conexiones por su cuenta.
"""
import gzip
import hashlib
import json
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

AGENTE = "RastroMX/1.0 (recolector de datos abiertos; github.com/Josuant/rastromx)"
REINTENTAR = {408, 425, 429, 500, 502, 503, 504}


class ErrorDescarga(Exception):
    """La página no se pudo obtener completa. Nunca se sigue con datos a medias."""


class NoExiste(ErrorDescarga):
    """El sitio respondió bien y dijo que esa página no existe."""


@dataclass
class Pagina:
    url: str
    texto: str
    obtenida: str
    sha256: str


class Cliente:
    def __init__(self, carpeta_cruda=None, pausa=1.0, intentos=4, espera=(15, 120),
                 fallas_max=5, sesion=None, dormir=time.sleep, reloj=time.monotonic):
        self.cruda = Path(carpeta_cruda) if carpeta_cruda else None
        self.pausa, self.intentos, self.espera = pausa, intentos, espera
        self.fallas_max = fallas_max
        self.sesion = sesion or requests.Session()
        self.sesion.headers["User-Agent"] = AGENTE
        self.dormir, self.reloj = dormir, reloj
        self._ultima = {}   # sitio -> momento de la última petición
        self._fallas = {}   # sitio -> páginas perdidas seguidas
        self.peticiones = 0

    def _ritmo(self, sitio):
        antes = self._ultima.get(sitio)
        if antes is not None:
            falta = self.pausa - (self.reloj() - antes)
            if falta > 0:
                self.dormir(falta)
        self._ultima[sitio] = self.reloj()

    def pedir(self, url, debe_tener=(), codificacion="utf-8", cierre="</html>"):
        """Devuelve la página completa o lanza ErrorDescarga.

        `debe_tener`: textos que prueban que es la página correcta y no un
        aviso de error o un bloqueo servido con código 200.
        `cierre`: con qué termina un documento completo.
        """
        def valida(contenido):
            return self._incompleta(contenido.decode(codificacion, "replace"), debe_tener, cierre)
        contenido = self._bajar(url, valida)
        return self._archivar(url, contenido.decode(codificacion, "replace"), contenido)

    def pedir_pdf(self, url):
        """Los bytes de un PDF completo. No se archiva: pesan mucho y tienen dirección fija."""
        return self._bajar(url, lambda b: "" if b[:1024].find(b"%PDF") >= 0 and b"%%EOF" in b[-2048:] else "el PDF llegó cortado")

    def pedir_tramo(self, url, desde, hasta):
        """(bytes, tamaño total) de un pedazo de un archivo grande, para no bajarlo entero."""
        total = [0]

        def valida(r):
            m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
            if not m or int(m[1]) != desde or len(r.content) != int(m[2]) - desde + 1:
                return "el pedazo llegó cortado"
            total[0] = int(m[3])
            return ""
        return self._bajar(url, valida, {"Range": f"bytes={desde}-{hasta}"}, 206), total[0]

    def _bajar(self, url, valida, cabeceras=None, codigo=200):
        sitio = urlparse(url).netloc
        if self._fallas.get(sitio, 0) >= self.fallas_max:
            raise ErrorDescarga(f"{sitio}: se dejó de insistir tras {self.fallas_max} páginas fallidas seguidas")
        motivo = ""
        for intento in range(1, self.intentos + 1):
            self._ritmo(sitio)
            self.peticiones += 1
            espera = 2 ** intento + random.random()
            try:
                r = self.sesion.get(url, timeout=self.espera, **({"headers": cabeceras} if cabeceras else {}))
                if r.status_code == codigo:
                    motivo = valida(r if cabeceras else r.content)
                    if not motivo:
                        self._fallas[sitio] = 0
                        return r.content
                elif r.status_code == 404:
                    self._fallas[sitio] = 0
                    raise NoExiste(f"{url}: código 404")
                else:
                    motivo = f"código {r.status_code}"
                    if r.status_code not in REINTENTAR:
                        break
                    aviso = r.headers.get("Retry-After", "")
                    if aviso.isdigit():
                        espera = min(int(aviso), 120)
            except requests.RequestException as e:
                motivo = type(e).__name__
            if intento < self.intentos:
                self.dormir(espera)
        self._fallas[sitio] = self._fallas.get(sitio, 0) + 1
        raise ErrorDescarga(f"{url}: {motivo}")

    @staticmethod
    def _incompleta(texto, debe_tener, cierre="</html>"):
        if cierre not in texto[-3000:].lower():
            return "la página llegó cortada"
        for t in debe_tener:
            if t not in texto:
                return f"la página no contiene «{t}»"
        return ""

    def _archivar(self, url, texto, contenido):
        ahora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        huella = hashlib.sha256(contenido).hexdigest()
        if self.cruda:
            self.cruda.mkdir(parents=True, exist_ok=True)
            nombre = re.sub(r"[^\w.=-]+", "_", url.split("//", 1)[1])[:120] + "-" + huella[:8] + ".html.gz"
            (self.cruda / nombre).write_bytes(gzip.compress(contenido, 6, mtime=0))
            with open(self.cruda / "indice.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"url": url, "archivo": nombre, "obtenida": ahora, "sha256": huella}) + "\n")
        return Pagina(url, texto, ahora, huella)


class ClienteDeArchivo:
    """Relee una corrida guardada, sin internet: sirve para repetir un análisis."""

    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self.indice = {}
        for linea in open(self.carpeta / "indice.jsonl", encoding="utf-8"):
            d = json.loads(linea)
            self.indice[d["url"]] = d
        self.peticiones = 0

    def pedir(self, url, debe_tener=(), codificacion="utf-8", cierre=""):
        d = self.indice.get(url)
        if not d:
            raise ErrorDescarga(f"{url}: no está en {self.carpeta}")
        b = gzip.decompress((self.carpeta / d["archivo"]).read_bytes())
        return Pagina(url, b.decode(codificacion, "replace"), d["obtenida"], d["sha256"])

    def pedir_pdf(self, url):
        raise ErrorDescarga(f"{url}: los PDF no se archivan")

    def pedir_tramo(self, url, desde, hasta):
        raise ErrorDescarga(f"{url}: los PDF no se archivan")
