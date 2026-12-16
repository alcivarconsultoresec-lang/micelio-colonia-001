"""Pruebas del runtime operativo y del despacho autónomo de misiones."""
import unittest

from micelio.operacion.run_freqtrade_habitat import (
    ejecutar_ciclo_operativo,
    preparar_misiones_iniciales,
    render,
)


class OrganismoFalso:
    def __init__(self):
        self.misiones = []
        self.llamadas = []

    def estado(self, consultar_plataforma=False):
        return {
            "misiones": {
                "total": len(self.misiones),
                "pendientes": len(self.misiones),
                "registros": list(self.misiones),
            }
        }

    def encolar_mision(self, tipo, espora="alfa", parametros=None):
        mision = {
            "id": "mis-%d" % (len(self.misiones) + 1),
            "tipo": tipo,
            "colonia": espora,
            "estado": "pendiente",
            "intentos": 0,
        }
        self.misiones.append(mision)
        self.llamadas.append(("encolar", tipo, espora))
        return mision

    def ciclo(self):
        self.llamadas.append(("mercado",))
        return [{"espora": "alfa", "action": "WAIT"}]

    def procesar_misiones(self, limite=None):
        self.llamadas.append(("misiones", limite))
        if not self.misiones:
            return []
        mision = self.misiones.pop(0)
        return [{"mision": mision["id"], "estado": "completada"}]


class RuntimeFreqtradeTests(unittest.TestCase):
    def test_habitat_nuevo_recibe_misiones_iniciales_una_sola_vez(self):
        org = OrganismoFalso()
        preparar_misiones_iniciales(org)
        preparar_misiones_iniciales(org)
        self.assertEqual(
            [m["tipo"] for m in org.misiones],
            ["programar_extraccion", "programar_clasificacion", "cooperar_capacidades"],
        )
        self.assertEqual(len(org.misiones), 3)

    def test_cada_ciclo_avanza_mercado_y_despacha_una_mision(self):
        org = OrganismoFalso()
        preparar_misiones_iniciales(org)
        mercado, misiones = ejecutar_ciclo_operativo(org)
        self.assertEqual(len(mercado), 1)
        self.assertEqual(misiones[0]["estado"], "completada")
        self.assertEqual(org.llamadas[-2:], [("mercado",), ("misiones", 1)])
        self.assertEqual(len(org.misiones), 2)

    def test_dashboard_muestra_estado_y_tipo_de_misiones(self):
        html = render({
            "mercado": {"esporas": [], "conexion": {"conectado": True, "dry_run": True}},
            "misiones": {
                "pendientes": 1,
                "total": 1,
                "registros": [{
                    "id": "mis-1",
                    "tipo": "programar_extraccion",
                    "colonia": "alfa",
                    "estado": "pendiente",
                    "intentos": 0,
                }],
            },
        })
        self.assertIn("Misiones y capacidades", html)
        self.assertIn("programar_extraccion", html)
        self.assertIn("Misiones pendientes", html)


if __name__ == "__main__":
    unittest.main()
