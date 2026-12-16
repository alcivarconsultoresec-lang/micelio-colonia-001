"""Habitat externo Gymnasium: adaptador, explorador, persistencia y dashboard."""

import json
import os
import shutil
import unittest

from micelio.habitat_externo.contrato import ActionRequest, validar_descriptor
from micelio.habitat_externo.gym_adapter import discretizar


def _hay_gym():
    import sys
    sys.path.insert(0, ".deps")
    try:
        import gymnasium
    except Exception:
        return False
    return hasattr(gymnasium, "make")


class HabitatExternoTests(unittest.TestCase):
    def setUp(self):
        self.raiz = os.path.join(".test-tmp", "externo")
        shutil.rmtree(self.raiz, ignore_errors=True)
        os.makedirs(self.raiz, exist_ok=True)

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_adaptador_observa_y_actua(self):
        from micelio.habitat_externo.gym_adapter import GymHabitat
        h = GymHabitat(deps=".deps")
        obs = h.reiniciar(semilla=3)
        self.assertEqual(len(obs), 4)
        obs2, r, terminado = h.actuar(1)
        self.assertEqual(len(obs2), 4)
        self.assertIn(r, (1.0,))
        self.assertIn(terminado, (True, False))
        h.cerrar()

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_contrato_ata_decision_a_observacion_y_consecuencia(self):
        from micelio.habitat_externo.gym_adapter import GymnasiumHabitatAdapter

        habitat = GymnasiumHabitatAdapter(deps=".deps")
        try:
            manifiesto = habitat.descubrir()
            self.assertEqual(validar_descriptor(manifiesto), [])
            inicial = habitat.iniciar(semilla=3)
            self.assertTrue(inicial.contexto_id.startswith("CartPole-v1:"))
            legal = habitat.acciones_disponibles(inicial)
            self.assertEqual(len(legal), 2)

            solicitud = ActionRequest(
                id="prueba:%s:0" % inicial.contexto_id,
                observacion_id=inicial.observacion_id,
                nombre="step",
                parametros={"accion": 1},
            )
            recibo = habitat.actuar(solicitud)
            self.assertTrue(recibo.aceptada)
            consecuencia = habitat.consecuencia(recibo.action_id)
            self.assertEqual(consecuencia.estado, "confirmada")
            self.assertEqual(consecuencia.observacion_origen_id,
                             inicial.observacion_id)
            self.assertEqual(consecuencia.recompensa, 1.0)
            pasos = habitat.environment.pasos
            self.assertEqual(habitat.actuar(solicitud), recibo)
            self.assertEqual(habitat.environment.pasos, pasos)

            conflicto = ActionRequest(
                id=solicitud.id,
                observacion_id=inicial.observacion_id,
                nombre="step",
                parametros={"accion": 0},
            )
            self.assertEqual(habitat.actuar(conflicto).estado,
                             "conflicto_idempotencia")
            obsoleta = ActionRequest(
                id="prueba-obsoleta",
                observacion_id=inicial.observacion_id,
                nombre="step",
                parametros={"accion": 0},
            )
            self.assertEqual(habitat.actuar(obsoleta).estado, "rechazada")
            self.assertEqual(habitat.environment.pasos, pasos)

            siguiente_episodio = habitat.iniciar(semilla=4)
            self.assertNotEqual(siguiente_episodio.contexto_id, inicial.contexto_id)
            self.assertEqual(habitat.environment.pasos, 0)
        finally:
            habitat.cerrar()

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_explorador_autonomo_usa_contrato_y_compara_control(self):
        from micelio.habitat_externo.explorador_autonomo import ExploradorAutonomo

        organismo = ExploradorAutonomo(
            salida=self.raiz, semilla=3, presupuesto_pasos=80, deps=".deps",
            checkpoint_pasos=10,
        )
        resultado = organismo.correr(episodios=100, eval_semillas=2)
        self.assertEqual(resultado["pasos"], 80)
        self.assertEqual(resultado["checkpoint_pasos"], 10)
        self.assertIn("retorno_control_aleatorio", resultado)
        self.assertEqual(len(resultado["semillas_evaluacion"]), 2)
        self.assertEqual(len(resultado["evaluacion_por_semilla"]), 2)
        self.assertEqual(
            resultado["victorias_vs_control"]
            + resultado["empates_vs_control"]
            + resultado["derrotas_vs_control"],
            2,
        )
        self.assertTrue(os.path.exists(os.path.join(self.raiz, "espora.json")))
        self.assertTrue(os.path.exists(os.path.join(self.raiz, "mapa.json")))
        self.assertTrue(os.path.exists(os.path.join(self.raiz, "resultado.json")))
        with open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8") as fh:
            tablero = fh.read()
        self.assertIn("evaluación reservada", tablero)

    def test_discretizacion_estable(self):
        self.assertEqual(discretizar((0.0, 0.0, 0.0, 0.0)),
                         (3, 2, 2, 2))
        self.assertNotEqual(discretizar((2.4, 2.0, 0.3, 2.0)), (3, 2, 2, 2))

    @unittest.skipUnless(_hay_gym(), "gymnasium no instalado en .deps")
    def test_explorador_persiste_identidad_y_q(self):
        from micelio.habitat_externo.explorador import Explorador
        e = Explorador(self.raiz, semilla=3)
        identidad = e.identidad
        e.correr(episodios=3, semillas_eval=2)
        self.assertEqual(len(e.q), len(e.q))
        e2 = Explorador(self.raiz, semilla=3)
        self.assertEqual(e2.identidad, identidad)
        self.assertEqual(e2.q, e.q)
        with open(os.path.join(self.raiz, "tablero.html"), encoding="utf-8") as fh:
            texto = fh.read()
        self.assertIn('<button type="button"', texto)
        self.assertIn("Actualizar datos ahora", texto)
        self.assertIn("HABITAT EXTERNO", texto)
        with open(os.path.join(self.raiz, "resultado.json"), encoding="utf-8") as fh:
            datos = json.load(fh)
        self.assertIn("mejora", datos)
