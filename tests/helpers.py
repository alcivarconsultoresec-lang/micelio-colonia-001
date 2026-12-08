"""Utilidades de prueba para MICELIO v3."""
import os
import shutil
import uuid

RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(RUNTIME_DIR, "data", "genoma_seed.json")


def fresh_dir(prefix="tmp-"):
    """Directorio temporal determinista bajo .test-tmp/.

    No usa tempfile.mkdtemp: en entornos con sandbox de escritura ese patron
    falla o bloquea. Aqui el directorio se crea con os.makedirs dentro del
    arbol del proyecto, que es escribible y ademas queda versionado aparte.
    """
    base = os.path.join(RUNTIME_DIR, ".test-tmp")
    os.makedirs(base, exist_ok=True)
    path = os.path.join(base, prefix + uuid.uuid4().hex[:8])
    os.makedirs(path, exist_ok=True)
    return path

def fresh_repo(prefix="colonia-"):
    root = fresh_dir(prefix)
    repo = os.path.join(root, "colonia")
    for sub in ("data", "memory", "output", "docs/data"):
        os.makedirs(os.path.join(repo, sub), exist_ok=True)
    shutil.copy2(SEED, os.path.join(repo, "data", "genoma.json"))
    return repo

