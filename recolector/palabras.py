"""Hace la tabla fija significado/palabras.*. Se corre a mano, casi nunca; no es parte del recolector diario.

    pip install numpy safetensors tokenizers wordfreq
    python -m recolector.palabras CARPETA_DEL_MODELO

El modelo es minishlab/potion-multilingual-128M (licencia MIT, huggingface.co). De él solo se toma la dirección de
cada palabra que aparece en las iniciativas o que es usual en español (lista wordfreq), reducida de 256 números de
32 bits a 128 de 4 bits. Si se rehace, hay que volver a publicar para que iniciativas.bin coincida."""
import sys
from collections import Counter
from pathlib import Path

from . import almacen
from .significado import CARPETA, DIM, PALABRA

USUALES = 40000


def main(modelo):
    import numpy as np
    from safetensors.numpy import load_file
    from tokenizers import Tokenizer
    from wordfreq import top_n_list
    modelo = Path(modelo)
    regs = almacen.leer(Path("datos/iniciativas.jsonl"))
    en = Counter(w for r in regs for w in set(PALABRA.findall((r["titulo"] + " . " + (r.get("sinopsis") or "")).lower())) if len(w) > 1)
    propias = [w for w in en if en[w] > 1]
    lista = sorted(set(propias) | {w for w in top_n_list("es", USUALES) if len(w) > 2 and PALABRA.fullmatch(w)})
    piezas = load_file(modelo / "model.safetensors")["embeddings"].astype("f4")
    t = Tokenizer.from_file(str(modelo / "tokenizer.json"))
    t.no_truncation(), t.no_padding()
    v = np.array([piezas[e.ids].mean(0) for e in t.encode_batch(lista, add_special_tokens=False)])
    rara = np.log((len(regs) + 1) / (np.array([en[w] for w in lista]) + 1))[:, None]      # las raras pesan más
    suyas = np.array([w in en for w in lista])
    v = (v - v[suyas].mean(0)) * rara
    v = v @ np.linalg.svd(v[suyas], full_matrices=False)[2][:DIM].T
    tope = np.abs(v).max(1, keepdims=True) + 1e-9
    q = np.round(v / tope * 7).astype(int) + 8
    CARPETA.mkdir(exist_ok=True)
    (CARPETA / "palabras.txt").write_text("\n".join(lista), encoding="utf-8")
    (CARPETA / "palabras.bin").write_bytes((tope[:, 0] / tope.max() * 65535).round().astype("<u2").tobytes()
                                          + (q[:, ::2] | q[:, 1::2] << 4).astype("u1").tobytes())
    print(len(lista), "palabras")


if __name__ == "__main__":
    main(sys.argv[1])
