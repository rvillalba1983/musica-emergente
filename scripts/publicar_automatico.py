#!/usr/bin/env python3
"""Publica automáticamente una entrada generada por IA en el diario.

Lee /tmp/entrada_ia.json, la inserta en data/diario.json (recálcula números),
la valida con revisar.py y si pasa, hace commit+push al repo.
Al final dispara refrescar.yml para actualizar vídeos y conciertos.

Requisitos: GITHUB_TOKEN con permisos contents: write y actions: write.
"""
import json
import os
import subprocess
import sys

import comun as c

ENTRADA = "/tmp/entrada_ia.json"


def _enriquecer_entrada(entrada):
    """Asegura que cada artista tenga foto y datos completos antes de validar."""
    for a in entrada.get("artistas", []):
        # Si tiene spotifyId pero no foto, intentar obtenerla de Spotify
        sid = a.get("spotifyId", "")
        if sid and not a.get("foto"):
            info = c.spotify_foto(sid)
            if info and info.get("foto"):
                a["foto"] = info["foto"]
                print(f"🖼️ Foto obtenida de Spotify para {a.get('nombre')}")


def main():
    if not os.path.exists(ENTRADA):
        print(f"❌ No existe {ENTRADA}", file=sys.stderr)
        sys.exit(1)

    with open(ENTRADA, encoding="utf-8") as f:
        entrada = json.load(f)

    # Enriquecer la entrada (fotos de Spotify, etc.)
    _enriquecer_entrada(entrada)

    # Hacer backup del diario original por si la validación falla
    with open("data/diario.json", encoding="utf-8") as f:
        diario_original = f.read()

    # Insertar al principio del diario
    diario = json.loads(diario_original)

    # Evitar duplicados por si acaso con misma fecha
    ids_existentes = {e["id"] for e in diario["entradas"]}
    if entrada["id"] in ids_existentes:
        print(f"⚠️ Ya existe entrada {entrada['id']}, la sustituyo en su posición")
        for i, e in enumerate(diario["entradas"]):
            if e["id"] == entrada["id"]:
                diario["entradas"][i] = entrada
                break
    else:
        diario["entradas"] = [entrada] + diario["entradas"]

    # Recalcular números: el más reciente es 1, luego 2, etc.
    for i, e in enumerate(diario["entradas"]):
        e["numero"] = i + 1

    with open("data/diario.json", "w", encoding="utf-8") as f:
        json.dump(diario, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # Validar con revisar.py
    result = subprocess.run(
        ["python3", "scripts/revisar.py", "--sin-red"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"❌ Validación falló, restaurando diario original")
        print("---- SALIDA DE REVISAR ----")
        print(result.stdout)
        print("---- STDERR DE REVISAR ----")
        print(result.stderr)
        with open("data/diario.json", "w", encoding="utf-8") as f:
            f.write(diario_original)
        sys.exit(1)

    # Commit y push
    subprocess.run(
        ["git", "config", "user.name", "github-actions[bot]"],
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        capture_output=True,
    )
    subprocess.run(["git", "add", "data/diario.json"], capture_output=True)
    result_commit = subprocess.run(
        ["git", "commit", "-m", f"Diario semanal {entrada['fecha']} (automática IA)"],
        capture_output=True,
        text=True,
    )
    if result_commit.returncode != 0 and "nothing to commit" not in result_commit.stderr:
        # Intentar pull/rebase
        subprocess.run(["git", "pull", "--rebase", "origin", "main"], capture_output=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], capture_output=True)

    # Disparar refrescar.yml para vídeos y conciertos
    subprocess.run(
        ["gh", "workflow", "run", "refrescar.yml", "--ref", "main"],
        capture_output=True,
    )

    print(f"✅ Entrada publicada: {entrada['fecha']} - {entrada['titulo']}")


if __name__ == "__main__":
    main()