"""Resiliencia de CHRONOS: interrupcion, recuperacion, duplicados, leases y reinicio."""

import os
import shutil
import tempfile
import unittest

from micelio.habitat import chronos


class TestChronosResiliencia(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "chronos-res")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_interrupcion_y_recuperacion_no_duplica(self):
        diario = chronos.Diario(os.path.join(self.raiz, "d.jsonl"))
        efectos = []
        entrada = {"cantidad": 2, "precio": 5.0}
        self.assertFalse(chronos._correr_mision_chronos(
            diario, "m", entrada, efectos, caer_en="validar")["completada"])
        fin = chronos._correr_mision_chronos(diario, "m", entrada, efectos)
        self.assertTrue(fin["completada"])
        self.assertEqual(diario.repeticiones, 1)
        self.assertFalse(chronos._correr_mision_chronos(diario, "m", entrada, efectos)["completada"] is False)

    def test_lease_expirado_y_liberado(self):
        ruta = os.path.join(self.raiz, "owner.json")
        a = chronos.Dueno(ruta, "a", ttl=2.0)
        b = chronos.Dueno(ruta, "b", ttl=2.0)
        self.assertTrue(a.adquirir(ahora=100.0))
        self.assertFalse(b.adquirir(ahora=100.5))
        self.assertTrue(b.adquirir(ahora=103.0))
        a.liberar()

    def test_supervisor_degrada_y_planificador_persiste(self):
        sup = chronos.Supervisor(max_reinicios=2, ventana_s=60.0)
        estados = [sup.fallo("x", ahora=1000.0 + i) for i in range(4)]
        self.assertTrue(estados[1]["reintentar"])
        self.assertTrue(estados[2]["degradada"])
        prog = chronos.Planificador(os.path.join(self.raiz, "p.json"))
        prog.programar("t1", 10.0)
        prog.programar("t2", 20.0)
        releido = chronos.Planificador(os.path.join(self.raiz, "p.json"))
        self.assertEqual(releido.vencidas(15.0), ["t1"])
