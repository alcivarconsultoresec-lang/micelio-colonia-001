"""Estado de la colonia para ejecución en GitHub Actions.

La colonia no puede vivir en el disco de una persona: tiene que vivir en el
repositorio. Pero el estado cambia en cada generación y un commit por corrida
inflaría el repositorio en semanas.

Solución:
- el estado viaja **comprimido** (`estado.json.gz`, ~25 KB en vez de 250 KB);
- el historial se guarda comprimido y **acotado** (las últimas N líneas);
- la rama `estado` se mantiene con **un solo commit** (amend + force-with-lease),
  así el repositorio no crece con el tiempo;
- nadie edita esa rama a mano: es estado de máquina, no historia de código.

Órdenes::

    python scripts/ci_estado.py restaurar    # baja el estado de la rama estado
    python scripts/ci_estado.py guardar      # comprime y prepara la publicación
    python scripts/ci_estado.py publicar     # commit + push a la rama estado
"""

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

BASE = ".runs/colonizacion-viva"
PUBLICACION = ".runs/publicacion"
RAMO_ESTADO = "estado"
MAX_LINEAS_HISTORIAL = 3000
RUTA_ESTADO = os.path.join(BASE, "estado.json")
RUTA_HISTORIAL = os.path.join(BASE, "historial.jsonl")


def _log(texto):
    print("[ci_estado] %s" % texto, flush=True)


def _git(*args, **kwargs):
    resultado = subprocess.run(["git"] + list(args), capture_output=True, text=True, **kwargs)
    return resultado.returncode, resultado.stdout.strip(), resultado.stderr.strip()


def _restaurar_desde_directorio(desde):
    """Restaura leyendo los archivos de un checkout de la rama estado."""
    restaurado = 0
    for nombre, destino in (("estado.json.gz", RUTA_ESTADO), ("historial.jsonl.gz", RUTA_HISTORIAL)):
        origen = os.path.join(desde, nombre)
        if not os.path.exists(origen):
            _log("aviso: %s no existe en %s" % (nombre, desde))
            continue
        try:
            with gzip.open(origen, "rb") as entrada, open(destino, "wb") as salida:
                shutil.copyfileobj(entrada, salida)
            restaurado += 1
            _log("restaurado %s (%d bytes)" % (nombre, os.path.getsize(destino)))
        except (OSError, gzip.BadGzipFile) as error:
            _log("no se pudo restaurar %s: %s" % (nombre, error))
    if os.path.exists(RUTA_ESTADO):
        try:
            estado = json.load(open(RUTA_ESTADO, encoding="utf-8"))
            _log("colonia retomada en generación %s con %s colonias" % (
                estado.get("generacion"), len(estado.get("colonias") or [])))
        except (OSError, json.JSONDecodeError) as error:
            _log("estado ilegible, se empieza de cero: %s" % error)
            os.unlink(RUTA_ESTADO)
    return 0 if restaurado else 0


def restaurar(remoto="origin/%s" % RAMO_ESTADO, desde=None):
    """Recupera estado e historial desde la rama de estado."""
    os.makedirs(BASE, exist_ok=True)
    if desde:
        return _restaurar_desde_directorio(desde)
    _git("fetch", "--depth", "1", "origin", RAMO_ESTADO)  # puede no existir todavia
    codigo, _, _ = _git("rev-parse", "--verify", remoto)
    if codigo != 0:
        _log("rama %s no existe todavía: la colonia empieza de cero" % remoto)
        return 0

    for nombre, destino in (("estado.json.gz", RUTA_ESTADO), ("historial.jsonl.gz", RUTA_HISTORIAL)):
        codigo, contenido, error = _git("show", "%s:%s" % (remoto, nombre))
        if codigo != 0:
            _log("aviso: %s no está en %s (%s)" % (nombre, remoto, error[:80]))
            continue
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(contenido.encode("utf-8", errors="surrogateescape"))
            ruta_tmp = tmp.name
        with gzip.open(ruta_tmp, "rb") as entrada, open(destino, "wb") as salida:
            shutil.copyfileobj(entrada, salida)
        os.unlink(ruta_tmp)
        _log("restaurado %s (%d bytes)" % (nombre, os.path.getsize(destino)))

    if os.path.exists(RUTA_ESTADO):
        try:
            estado = json.load(open(RUTA_ESTADO, encoding="utf-8"))
            _log("colonia retomada en generación %s con %s colonias" % (
                estado.get("generacion"), len(estado.get("colonias") or [])))
        except (OSError, json.JSONDecodeError) as error:
            _log("estado ilegible, se empieza de cero: %s" % error)
            os.unlink(RUTA_ESTADO)
    return 0


def guardar(destino=PUBLICACION):
    """Comprime estado e historial para publicarlos."""
    os.makedirs(destino, exist_ok=True)
    if not os.path.exists(RUTA_ESTADO):
        _log("no hay estado que guardar")
        return 1

    with open(RUTA_ESTADO, "rb") as entrada, gzip.open(
            os.path.join(destino, "estado.json.gz"), "wb", compresslevel=9) as salida:
        shutil.copyfileobj(entrada, salida)

    lineas = []
    if os.path.exists(RUTA_HISTORIAL):
        with open(RUTA_HISTORIAL, encoding="utf-8", errors="ignore") as handle:
            lineas = handle.readlines()[-MAX_LINEAS_HISTORIAL:]
    with gzip.open(os.path.join(destino, "historial.jsonl.gz"), "wt", encoding="utf-8",
                   compresslevel=9) as salida:
        salida.writelines(lineas)

    # Registro de la corrida de cognición (exista o no la clave): se publica para
    # que el motivo de un fallo sea auditable en vez de invisible.
    log_externo = os.path.join(".runs", "externo.log")
    if os.path.exists(log_externo):
        shutil.copy2(log_externo, os.path.join(destino, "externo.log"))

    # La evidencia de cognición externa nace en el runner efímero: se copia para
    # publicarla en la rama estado, de modo que un tercero pueda auditarla.
    raiz_externos = os.path.join("experimentos", "externos")
    if os.path.isdir(raiz_externos):
        destino_externos = os.path.join(destino, "externos")
        shutil.rmtree(destino_externos, ignore_errors=True)
        shutil.copytree(raiz_externos, destino_externos)
        _log("evidencia externa adjunta: %s carpetas" % len(os.listdir(destino_externos)))

    estado = json.load(open(RUTA_ESTADO, encoding="utf-8"))
    resumen = {
        "generacion": estado.get("generacion"),
        "colonias": len(estado.get("colonias") or []),
        "espacios": len(estado.get("espacios") or {}),
        "tareas_mundo": len(estado.get("mundo") or []),
        "actualizado": estado.get("actualizado"),
        "publicado_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(os.path.join(destino, "resumen.json"), "w", encoding="utf-8") as handle:
        json.dump(resumen, handle, indent=2, ensure_ascii=False)
    _log("preparado: generación %s · %s colonias · %s KB" % (
        resumen["generacion"], resumen["colonias"],
        round(os.path.getsize(os.path.join(destino, "estado.json.gz")) / 1024, 1)))
    return 0


def _rama_existe():
    codigo, _, _ = _git("rev-parse", "--verify", "origin/%s" % RAMO_ESTADO)
    return codigo == 0


def publicar(destino=PUBLICACION, mensaje=None):
    """Publica con transaccion: si otro proceso escribio antes, reintenta."""
    for intento in range(1, 4):
        try:
            codigo = _publicar(destino, mensaje)
        except Exception as error:  # noqa: BLE001
            import traceback
            _log("ERROR publicando (intento %d): %s" % (intento, error))
            _log(traceback.format_exc()[-500:])
            codigo = 4
        if codigo == 0:
            return 0
        if codigo != 1:
            return codigo
        _log("reintento %d/3: otro proceso modifico la rama; se re-clona" % intento)
        time.sleep(0.5 * intento)
    _log("publicacion NO verificada tras 3 intentos")
    return 1


def _publicar(destino=PUBLICACION, mensaje=None, url_remoto=None, trabajo=None):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not repo or not token:
        _log("faltan GITHUB_REPOSITORY o GITHUB_TOKEN")
        return 2

    url = url_remoto or "https://x-access-token:%s@github.com/%s.git" % (token, repo)
    trabajo = trabajo or os.path.join(".runs", "worktree-estado")
    try:
        if os.path.isdir(trabajo):
            shutil.rmtree(trabajo, ignore_errors=True)
        os.makedirs(trabajo, exist_ok=True)
    except OSError as error:
        _log("no se pudo preparar el directorio de trabajo: %s" % error)
        return 3

    # Se intenta clonar SIEMPRE la rama existente: si se rehace desde cero por un
    # fallo de deteccion, se pierden archivos ya publicados (paso real: desaparecio
    # cumplimiento.json). Solo si el clon falla de verdad se crea la rama.
    codigo, _, error = _git("clone", "--depth", "1", "--branch", RAMO_ESTADO, url, trabajo)
    if codigo == 0:
        amend = True
    else:
        shutil.rmtree(trabajo, ignore_errors=True)
        os.makedirs(trabajo, exist_ok=True)
        _git("init", trabajo)
        _git("-C", trabajo, "checkout", "--orphan", RAMO_ESTADO)
        amend = False
        _log("rama %s no existia: se crea (clon: %s)" % (RAMO_ESTADO, error[:120]))

    for nombre in ("estado.json.gz", "historial.jsonl.gz", "resumen.json", "cumplimiento.json"):
        origen = os.path.join(destino, nombre)
        if os.path.exists(origen):
            shutil.copy2(origen, os.path.join(trabajo, nombre))
    if os.path.exists(os.path.join(destino, "index.html")):
        shutil.copy2(os.path.join(destino, "index.html"), os.path.join(trabajo, "index.html"))
    if os.path.exists(os.path.join(destino, "externo.log")):
        shutil.copy2(os.path.join(destino, "externo.log"), os.path.join(trabajo, "externo.log"))
    origen_externos = os.path.join(destino, "externos")
    if os.path.isdir(origen_externos):
        shutil.rmtree(os.path.join(trabajo, "externos"), ignore_errors=True)
        shutil.copytree(origen_externos, os.path.join(trabajo, "externos"))

    with open(os.path.join(trabajo, "LEEME.md"), "w", encoding="utf-8") as handle:
        handle.write(
            "# Estado vivo de MICELIO\n\n"
            "Esta rama la escribe el workflow `Colonia núcleo`. No editar a mano.\n\n"
            "- `estado.json.gz` — estado de la colonia (comprimido).\n"
            "- `historial.jsonl.gz` — últimas generaciones, append-only.\n"
            "- `index.html` — observatorio generado desde ese estado.\n"
            "- `resumen.json` — resumen legible de la última corrida.\n\n"
            "La rama se reescribe con un único commit por corrida (amend) para que el\n"
            "repositorio no crezca con el tiempo.\n")

    _git("-C", trabajo, "add", "-A")
    _git("-C", trabajo, "config", "user.name", "MICELIO colonia")
    _git("-C", trabajo, "config", "user.email", "colonia@micelio.invalid")
    texto = mensaje or "estado: %s" % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if amend:
        codigo, _, error = _git("-C", trabajo, "commit", "--amend", "-m", texto)
    else:
        codigo, _, error = _git("-C", trabajo, "commit", "-m", texto)
    if codigo != 0:
        _log("sin cambios que publicar (%s)" % error[:120])
        return 0

    # Como el push usa una URL directa (no el remoto con nombre "origin"),
    # --force-with-lease sin SHA explícito no puede resolver de forma fiable
    # la referencia esperada y Git responde "stale info" incluso sin carrera.
    # Leemos el SHA remoto y lo fijamos en el lease: si otro escritor publica
    # después de esta lectura, el push se rechaza y publicar() re-clona/reintenta.
    if amend:
        codigo, salida_lease, error_lease = _git(
            "ls-remote", url, "refs/heads/%s" % RAMO_ESTADO)
        esperado = (salida_lease or "").split()[0] if (salida_lease or "").strip() else ""
        if codigo != 0 or not esperado:
            _log("no se pudo obtener SHA remoto para lease: %s" % error_lease[:160])
            return 1
        modo_force = "--force-with-lease=refs/heads/%s:%s" % (RAMO_ESTADO, esperado)
    else:
        # Creación atómica: solo publicar si la rama continúa sin existir.
        modo_force = "--force-with-lease=refs/heads/%s:" % RAMO_ESTADO

    _log("publicando %s archivos desde %s" % (len(os.listdir(trabajo)), trabajo))
    # La URL ya lleva la credencial: se empuja contra ella directamente, sin
    # depender de un remoto configurado ni de helpers (que fallan en sandboxes).
    codigo, _, error = _git("-C", trabajo,
                            "-c", "credential.helper=",
                            "-c", "core.askPass=",
                            "push", modo_force,
                            url, "HEAD:refs/heads/%s" % RAMO_ESTADO)
    if codigo != 0:
        _log("push rechazado: %s" % error[:200])
        return 1
    _, local, _ = _git("-C", trabajo, "rev-parse", "HEAD")
    _, salida, _ = _git("ls-remote", url, "refs/heads/%s" % RAMO_ESTADO)
    remoto = (salida or "").split()[0] if (salida or "").strip() else ""
    if local.strip() != remoto:
        _log("PUBLICACION NO VERIFICADA: local=%s remoto=%s" % (local.strip()[:12], remoto[:12]))
        return 1
    _log("rama %s actualizada y verificada: %s" % (RAMO_ESTADO, remoto[:12]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Estado de la colonia en CI")
    parser.add_argument("orden", choices=["restaurar", "guardar", "publicar", "todo"])
    parser.add_argument("--destino", default=PUBLICACION)
    parser.add_argument("--mensaje", default=None)
    parser.add_argument("--desde", default=None)
    args = parser.parse_args(argv)
    if args.orden == "restaurar":
        return restaurar(desde=args.desde)
    if args.orden == "guardar":
        return guardar(args.destino)
    if args.orden == "publicar":
        return publicar(args.destino, args.mensaje)
    codigo = restaurar()
    if codigo == 0:
        codigo = publicar(args.destino)
    return codigo


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
