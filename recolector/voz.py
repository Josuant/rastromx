"""Graba un guion con dos voces que se turnan por renglón, con VoxCPM2 en la propia máquina: el texto no sale de ella.

  python -m recolector.voz reportes/salud_2026-12-07.guion.txt reportes/salud_2026-12-07.mp3 --modelo carpeta/VoxCPM2
  python -m recolector.voz frases.txt carpeta/ --modelo carpeta/VoxCPM2      un .wav por renglón, para redes.js
                                                                            (con --voz mujer, narra una sola)

Pide `voxcpm`, `soundfile` y `ffmpeg`. Sin tarjeta gráfica tarda unas cuatro veces lo que dura el audio.
Las voces de `voces/` son inventadas: salieron de una descripción, no de grabar ni imitar a nadie. `MUESTRA` es lo que dicen.
"""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

VOCES = [Path(__file__).resolve().parent / "voces" / f"{v}.flac" for v in ("mujer", "hombre")]
MUESTRA = ("El 10 de diciembre hubo trescientos dieciocho votos a favor y ciento cinco en contra. ¿Qué cambia? "
           "Los hospitales privados deberán publicar sus catálogos de precios y entregar estados de cuenta diarios.")
UNO = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno "
       "veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
DIEZ = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
CIEN = "ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()


def letras(n):
    if n < 30:
        return UNO[n]
    if n < 100:
        return DIEZ[n // 10 - 3] + (f" y {UNO[n % 10]}" if n % 10 else "")
    if n < 1000:
        return "cien" if n == 100 else CIEN[n // 100 - 1] + (" " + letras(n % 100) if n % 100 else "")
    if n < 1_000_000:
        k = n // 1000
        return (("" if k == 1 else corto(letras(k)) + " ") + "mil" + (" " + letras(n % 1000) if n % 1000 else ""))
    raise ValueError(f"{n} es demasiado grande para leerlo")


def corto(t):
    """Antes de un masculino: veintiún, treinta y un."""
    return re.sub(r"veintiuno$", "veintiún", re.sub(r"\buno$", "un", t))


def femenino(t):
    return re.sub(r"cientos\b", "cientas", re.sub(r"quinientos\b", "quinientas", re.sub(r"uno$", "una", t)))


def hablado(t):
    """Las cifras y siglas como se dicen: el modelo a veces tropieza con los dígitos."""
    n = lambda s: int(s.replace(",", ""))
    t = re.sub(r"\$(\d[\d,]*)\.(\d\d)", lambda m: f"{corto(letras(n(m[1])))} peso{'s' * (n(m[1]) != 1)} con {letras(int(m[2]))} centavos", t)
    t = re.sub(r"\$(\d[\d,]*)", lambda m: f"{corto(letras(n(m[1])))} pesos", t)
    t = re.sub(r"(\d+)%", lambda m: letras(int(m[1])) + " por ciento", t)
    t = re.sub(r"\b1 de (?=enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)", "primero de ", t)
    t = re.sub(r"\b(\d[\d,]*) a (?=\d[\d,]* UMA\b)", r"\1 umas, hasta ", t)  # "doscientos cincuenta a cinco mil" suena a 255 mil
    t = re.sub(r"\bUMA\b", "umas", t).replace("Rastro eme equis", "RastroMX")  # escrito así lo dice de corrido
    t = re.sub(r"\b(\d[\d,]*)(?= (?:iniciativas|horas|personas|umas|semanas|empresas)\b)", lambda m: femenino(letras(n(m[1]))), t)
    t = re.sub(r"\b(\d{1,3}(?:,\d{3})+|\d+)(?= (?:votos|días|años|meses|puntos)\b)", lambda m: corto(letras(n(m[1]))), t)
    return re.sub(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+\b", lambda m: letras(n(m[0])), t)


def graba(renglones, modelo, voces=VOCES):
    """[(audio, frecuencia)], uno por renglón. Cada voz sigue a su muestra, para sonar igual de principio a fin."""
    import torch
    if not hasattr(torch.jit, "script"):  # quitado en PyTorch 2.16; voxcpm lo usa solo para acelerar
        torch.jit.script = lambda f: f
    from voxcpm import VoxCPM
    m = VoxCPM.from_pretrained(str(modelo), load_denoiser=False)
    for i, r in enumerate(renglones):
        torch.manual_seed(7 + i)
        v = str(voces[i % len(voces)])
        yield m.generate(text=hablado(r), prompt_wav_path=v, prompt_text=MUESTRA, reference_wav_path=v, cfg_value=2.0, inference_timesteps=10), m.tts_model.sample_rate


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.voz")
    p.add_argument("guion", type=Path)
    p.add_argument("salida", type=Path, help="un .mp3, o una carpeta para un .wav por renglón")
    p.add_argument("--modelo", required=True, type=Path)
    p.add_argument("--voz", choices=[v.stem for v in VOCES], help="una sola voz para todo; si no, se turnan")
    a = p.parse_args(argv)
    voces = [v for v in VOCES if a.voz in (None, v.stem)]
    import numpy as np
    import soundfile as sf
    rs = [r.strip() for r in a.guion.read_text(encoding="utf-8").splitlines() if r.strip()]
    if a.salida.suffix != ".mp3":
        a.salida.mkdir(parents=True, exist_ok=True)
        for i, (w, hz) in enumerate(graba(rs, a.modelo, voces)):
            sf.write(a.salida / f"{i}.wav", w, hz)
        return
    trozos = []
    for i, (w, hz) in enumerate(graba(rs, a.modelo, voces)):
        trozos += [w, np.zeros(int(hz * .5), dtype=w.dtype)]
        print(f"{i + 1}/{len(rs)}: {len(w) / hz:.1f} s", flush=True)
    with tempfile.TemporaryDirectory() as t:
        sf.write(f"{t}/a.wav", np.concatenate(trozos), hz)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{t}/a.wav", "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "128k", str(a.salida)], check=True)


if __name__ == "__main__":
    main()
