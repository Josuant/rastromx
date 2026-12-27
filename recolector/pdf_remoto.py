"""Leer unas cuantas hojas de un PDF enorme sin bajarlo entero.

Los expedientes de la biblioteca pesan 50 MB o más por las hojas escaneadas. El sitio entrega pedazos, así que se
pide el índice del PDF y solo las hojas que hacen falta: menos de 1 MB por la portada.
"""
import io
import logging

from .red import ErrorDescarga
from .texto import limpio

BLOQUE = 1 << 16


class Remoto(io.RawIOBase):
    """Un archivo que se lee por pedazos desde internet."""

    def __init__(self, cliente, url, tope):
        self.cliente, self.url, self.tope = cliente, url, tope
        self.lugar, self.bloques = 0, {}
        self.bloques[0], self.largo = cliente.pedir_tramo(url, 0, BLOQUE - 1)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.lugar

    def seek(self, n, desde=0):
        self.lugar = max(0, (0, self.lugar, self.largo)[desde] + n)
        return self.lugar

    def bloque(self, i):
        if i not in self.bloques:
            if len(self.bloques) * BLOQUE >= self.tope:
                raise ErrorDescarga(f"{self.url}: pasa de {self.tope >> 20} MB")
            self.bloques[i], _ = self.cliente.pedir_tramo(self.url, i * BLOQUE, min(self.largo, (i + 1) * BLOQUE) - 1)
        return self.bloques[i]

    def read(self, n=-1):
        n = self.largo - self.lugar if n is None or n < 0 else min(n, self.largo - self.lugar)
        if n <= 0:
            return b""
        if n > self.tope:
            raise ErrorDescarga(f"{self.url}: habría que bajarlo entero")
        a, z = self.lugar // BLOQUE, (self.lugar + n - 1) // BLOQUE
        junto = b"".join(self.bloque(i) for i in range(a, z + 1))
        inicio = self.lugar - a * BLOQUE
        self.lugar += n
        return junto[inicio:inicio + n]

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def hojas(cliente, url, del_final=False, tope=12 << 20):
    """El texto de cada hoja, una por una, desde el principio o desde el final. Baja solo las que se consumen."""
    from pypdf import PageObject, PdfReader
    from pypdf.generic import NameObject
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    # strict: sin eso pypdf recorre el archivo completo para revisar el índice
    lector = PdfReader(Remoto(cliente, url, tope), strict=True)
    pila = [(lector.root_object["/Pages"], {})]
    while pila:
        nodo, hereda = pila.pop()
        nodo = nodo.get_object()
        hereda = {**hereda, **{k: nodo.raw_get(k) for k in ("/Resources", "/MediaBox") if k in nodo}}
        if "/Kids" in nodo:
            hijos = list(nodo["/Kids"])
            pila += [(h, hereda) for h in (hijos if del_final else reversed(hijos))]
            continue
        hoja = PageObject(lector)
        hoja.update({NameObject(k): v for k, v in {**hereda, **{k: nodo.raw_get(k) for k in nodo}}.items()})
        yield limpio(hoja.extract_text())
