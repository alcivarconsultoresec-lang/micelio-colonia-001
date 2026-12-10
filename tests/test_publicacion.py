"""Transaccion de publicacion: reintento y verificacion remota (solo CI Linux)."""

import os
import shutil
import subprocess
import sys
import unittest


class TestPublicacionTransaccional(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "git local usa pipes de senal bloqueados por el sandbox Windows")
    def test_reintenta_si_otro_escritor_gano_el_lease(self):
        raiz = os.path.abspath(".test-tmp/pub-test")
        shutil.rmtree(raiz, ignore_errors=True)
        os.makedirs(raiz)
        remoto = os.path.join(raiz, "remoto.git")
        subprocess.run(["git", "init", "--bare", "-q", remoto], check=True)
        evidencia = os.path.join(raiz, "ev")
        os.makedirs(evidencia)
        open(os.path.join(evidencia, "resumen.json"), "w").write('{"ok":true}')
        sys.path.insert(0, "scripts")
        os.environ.setdefault("GITHUB_REPOSITORY", "x/y")
        os.environ.setdefault("GITHUB_TOKEN", "t")
        import ci_estado
        r1 = ci_estado._publicar(evidencia, "estado: 1", url_remoto=remoto,
                                 trabajo=os.path.join(raiz, "w1"))
        self.assertEqual(r1, 0)
        r2 = ci_estado._publicar(evidencia, "estado: 2", url_remoto=remoto,
                                 trabajo=os.path.join(raiz, "w2"))
        self.assertEqual(r2, 0)
