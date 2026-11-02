"""Monta os vídeos a partir dos manifestos da gravação: um MP4 por capítulo, o vídeo completo com
marcadores de capítulo e as legendas .srt. O ffmpeg roda no contêiner provnoc-ffmpeg:1.

Uso: python montar.py [pasta_saida] [destino]"""
import array
import json
import subprocess
import sys
import wave
from pathlib import Path

AQUI = Path(__file__).parent
SAIDA = AQUI / (sys.argv[1] if len(sys.argv) > 1 else "saida")
DEST = (Path(sys.argv[2]) if len(sys.argv) > 2 else AQUI / "final").resolve()
DEST.mkdir(parents=True, exist_ok=True)
VOZ = AQUI / "voz"
TAXA = 16000
FADE = 0.45
sys.path.insert(0, str(AQUI))
from roteiro import TITULOS  # noqa: E402


def ffmpeg(*args):
    cmd = ["docker", "run", "--rm", "-v", f"{AQUI}:/w", "-v", f"{DEST}:/d", "provnoc-ffmpeg:1", "-hide_banner",
           "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("ffmpeg falhou:\n" + r.stderr[-3000:])


def ffprobe_dur(caminho_d: str) -> float:
    r = subprocess.run(["docker", "run", "--rm", "--entrypoint", "ffprobe", "-v", f"{DEST}:/d", "provnoc-ffmpeg:1",
                        "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", caminho_d],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def hms(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(falas, desloc=0.0, n0=1):
    blocos = []
    for i, f in enumerate(falas, n0):
        blocos.append(f"{i}\n{hms(f['t'] + desloc)} --> {hms(f['t'] + desloc + f['dur'])}\n{f['texto']}\n")
    return "\n".join(blocos)


def capitulo(nome: str, n: int):
    pasta = SAIDA / nome
    man = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    total = man["duracao"]
    quadros = man["quadros"]
    # vídeo: cada quadro fica na tela até o próximo (tempo real da gravação)
    linhas = ["ffconcat version 1.0"]
    for i, (t, arq) in enumerate(quadros):
        prox = quadros[i + 1][0] if i + 1 < len(quadros) else total
        linhas += [f"file '{arq}'", f"duration {max(prox - t, 0.001):.4f}"]
    linhas.append(f"file '{quadros[-1][1]}'")
    (pasta / "quadros" / "lista.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    # áudio: cada frase no instante em que foi narrada
    amostras = array.array("h", bytes(2 * int(TAXA * (total + 1))))
    for f in man["falas"]:
        with wave.open(str(VOZ / f["arquivo"])) as w:
            assert w.getframerate() == TAXA and w.getnchannels() == 1
            dados = array.array("h", w.readframes(w.getnframes()))
        ini = int(f["t"] * TAXA)
        fim = min(ini + len(dados), len(amostras))
        amostras[ini:fim] = dados[:fim - ini]
    with wave.open(str(pasta / "narracao.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(amostras.tobytes())
    (DEST / f"{n:02d} - {TITULOS[n - 1]}.srt").write_text(srt(man["falas"]), encoding="utf-8")
    saida = f"/d/{n:02d} - {TITULOS[n - 1]}.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", f"/w/{SAIDA.name}/{nome}/quadros/lista.txt",
           "-i", f"/w/{SAIDA.name}/{nome}/narracao.wav",
           "-vf", f"fps=30,scale=1920:1080:flags=lanczos,format=yuv420p,fade=t=in:st=0:d={FADE},"
                  f"fade=t=out:st={total - FADE:.3f}:d={FADE}",
           "-af", f"highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,afade=t=out:st={total - FADE:.3f}:d={FADE}",
           "-ac", "2", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high", "-c:a", "aac", "-b:a", "160k",
           "-metadata", f"title=ProvNOC — {n:02d}. {TITULOS[n - 1]}", "-metadata", "language=por",
           "-movflags", "+faststart", saida)
    print(f"{saida}: {total:.1f} s")
    return man


def completo(caps):
    mans = {}
    lista, meta, legendas, t, n_leg = [], [";FFMETADATA1", "title=Tutorial ProvNOC"], [], 0.0, 1
    for n in caps:
        nome = f"{n:02d} - {TITULOS[n - 1]}"
        dur = ffprobe_dur(f"/d/{nome}.mp4")
        mans[n] = json.loads((SAIDA / f"cap{n:02d}" / "manifesto.json").read_text(encoding="utf-8"))
        lista.append(f"file '/d/{nome}.mp4'")
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t * 1000)}", f"END={int((t + dur) * 1000)}",
                 f"title={n}. {TITULOS[n - 1]}"]
        legendas.append(srt(mans[n]["falas"], t, n_leg))
        n_leg += len(mans[n]["falas"])
        t += dur
    (DEST / "lista.txt").write_text("\n".join(lista) + "\n", encoding="utf-8")
    (DEST / "capitulos.txt").write_text("\n".join(meta) + "\n", encoding="utf-8")
    (DEST / "ProvNOC - Tutorial completo.srt").write_text("\n".join(legendas), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", "0", "-i", "/d/lista.txt", "-i", "/d/capitulos.txt", "-map_metadata", "1",
           "-map_chapters", "1", "-c", "copy", "-movflags", "+faststart", "/d/ProvNOC - Tutorial completo.mp4")
    (DEST / "lista.txt").unlink()
    (DEST / "capitulos.txt").unlink()
    print(f"completo: {t / 60:.1f} min")
    return t


if __name__ == "__main__":
    caps = [n for n in range(1, 11) if (SAIDA / f"cap{n:02d}" / "manifesto.json").exists()]
    for n in caps:
        capitulo(f"cap{n:02d}", n)
    completo(caps)
