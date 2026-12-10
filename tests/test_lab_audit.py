"""Regresiones H1-H2 de la auditoria: evaluacion determinista y reanudacion."""

import os
import shutil
import unittest

from micelio.game001.qlearning import AgenteQ
from micelio.lab import campana, sujetos


class AuditoriaH1H2(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "lab-audit")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    def test_h1_evaluacion_en_memoria_igual_a_disco(self):
        s = sujetos.Game001Sujeto()
        agente = s.entrenar(6, 4)
        agente.epsilon = 0.0
        ruta = os.path.join(self.raiz, "m.json")
        agente.guardar(ruta)
        cargado = AgenteQ.cargar(ruta)
        cargado.epsilon = 0.0
        for semilla in (1000, 1001):
            self.assertEqual(s.evaluar(agente, "lateral", semilla, "agente"),
                             s.evaluar(cargado, "lateral", semilla, "agente"))

    def test_h2_reanudar_mismo_id_no_duplica(self):
        campana.PERFILES["tiny2"] = {"entrenamientos": 1, "episodios": 4,
                                     "semillas_eval": 2, "variantes": ["ninguna"]}
        try:
            r1 = campana.ejecutar("tiny2", self.raiz, experimento_id="EXP-AUDIT")
            r2 = campana.ejecutar("tiny2", self.raiz, experimento_id="EXP-AUDIT")
            self.assertEqual(r1["experimento"], "EXP-AUDIT")
            self.assertEqual(r2["lote"]["ejecutadas"], 0)
        finally:
            campana.PERFILES.pop("tiny2", None)

    def test_p_bilateral_coherente_con_ic(self):
        from micelio.lab.estadistica import bootstrap_diferencias
        r = bootstrap_diferencias([1.0, 2.0, 3.0, 2.5, 1.5])
        self.assertIn("p_bilateral", r)
        self.assertLess(r["p_bilateral"], 0.20)
