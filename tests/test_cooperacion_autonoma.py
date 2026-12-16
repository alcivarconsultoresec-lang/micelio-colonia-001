"""Pruebas del ciclo autónomo de cooperación por contratos."""
import tempfile
import unittest

from micelio.habitat import Habitat
from micelio.habitat import programador
from micelio.habitat.cooperacion import CoordinadorCooperacion


class CooperacionAutonomaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.habitat = Habitat(self.tmp.name, "cooperacion-autonoma-test")
        self.colonias = {
            nombre: self.habitat.crear_colonia(nombre, [especialidad])
            for nombre, especialidad in (
                ("colonia-lectora", "extraccion"),
                ("colonia-formateadora", "formateo"),
                ("colonia-clasificadora", "clasificacion"),
                ("colonia-etiquetadora", "etiquetado"),
                ("colonia-solicitante", "integracion"),
            )
        }
        herramientas = (
            ("colonia-lectora", programador.programar_extractor),
            ("colonia-formateadora", programador.programar_formateador),
            ("colonia-clasificadora", programador.programar_clasificador),
            ("colonia-etiquetadora", programador.programar_etiquetador),
        )
        for nombre, fabrica in herramientas:
            colonia = self.colonias[nombre]
            herramienta = fabrica(colonia["id"])
            self.habitat.registrar_herramienta(herramienta, colonia["id"])
        self.coordinador = CoordinadorCooperacion(self.habitat)

    def tearDown(self):
        self.tmp.cleanup()

    def _contrato(self):
        return {
            "entrada": {"tipo": "dict", "campos": ["texto"]},
            "salida": {"tipo": "dict", "campos": ["paso_a", "paso_b", "comunes"]},
        }

    def test_descubre_ofertas_verificadas_de_tres_especialidades(self):
        ofertas = self.coordinador.descubrir()
        tipos = {x["tipo"] for x in ofertas}
        self.assertTrue({"extraccion", "formateo", "clasificacion", "etiquetado"}.issubset(tipos))
        self.assertEqual(len(ofertas), 4)
        self.assertTrue(all(x["verificada"] and x["hash"] for x in ofertas))

    def test_descubre_dos_combinaciones_y_seleccion_reproducible(self):
        solicitud = self.coordinador.solicitar(
            self.colonias["colonia-solicitante"]["id"], self._contrato()
        )
        primera = self.coordinador.candidatos(solicitud)
        segunda = self.coordinador.candidatos(solicitud)
        self.assertEqual(len(primera), 2, primera)
        self.assertEqual(primera, segunda)
        self.assertEqual(primera[0]["a"], segunda[0]["a"])
        self.assertNotEqual(primera[0]["proveedor_a"], primera[0]["proveedor_b"])

    def test_compara_baseline_individual_cooperacion_y_retencion(self):
        solicitante = self.colonias["colonia-solicitante"]["id"]
        solicitud = self.coordinador.solicitar(solicitante, self._contrato())
        resultado = self.coordinador.cooperar(solicitud)
        self.assertTrue(resultado["ok"], resultado)
        casos = [
            {"semilla": 11, "entrada": {"texto": "Factura pedido: A-11 unidades: 2"},
             "esperado": {"etiqueta": "etiqueta:factura"}},
            {"semilla": 23, "entrada": {"texto": "pedido: B-23 unidades: 4"},
             "esperado": {"etiqueta": "etiqueta:pedido"}},
            {"semilla": 47, "entrada": {"texto": "Factura pedido: C-47 precio: 9,5"},
             "esperado": {"etiqueta": "etiqueta:factura"}},
        ]
        informe = self.coordinador.evaluar(solicitud, resultado, casos)
        self.assertTrue(informe["ok"], informe)
        self.assertEqual(informe["n"], 3)
        self.assertEqual(informe["semillas"], [11, 23, 47])
        self.assertGreater(informe["cooperativo"]["calidad"],
                           informe["baseline"]["calidad"], informe)
        self.assertGreater(informe["cooperativo"]["calidad"],
                           informe["individual"]["calidad"], informe)
        self.assertTrue(informe["retencion_comprobada"], informe)
        self.assertEqual(informe["interpretacion"], "mejora_observada_en_muestra")
        self.assertEqual(informe["metrica"], "exactitud_paso_b")
        self.assertTrue(informe["oraculo_independiente"])
        from micelio.habitat import observatorio
        destino = self.tmp.name + "/observatorio.html"
        observatorio.generar(self.habitat.estado(), destino)
        with open(destino, encoding="utf-8") as handle:
            dashboard = handle.read()
        self.assertIn("Cooperación autónoma entre colonias", dashboard)
        self.assertIn("calidad coop./base", dashboard)
        self.assertIn("mejora_observada_en_muestra", dashboard)

    def test_planificador_ejecuta_mision_de_cooperacion_descubierta(self):
        from micelio.habitat import Planificador
        plan = Planificador(self.habitat)
        plan.encolar(
            "cooperar_descubierto",
            self.colonias["colonia-solicitante"]["id"],
            {"contrato": self._contrato(), "solicitud_id": "desde-planificador"},
        )
        resultado = plan.procesar(limite=1)[0]
        self.assertEqual(resultado["estado"], "completada", resultado)
        self.assertTrue(resultado["resultado"]["ok"], resultado)
        self.assertTrue(resultado["resultado"]["evaluacion"]["ok"])
        self.assertIn("interpretacion", resultado["resultado"]["evaluacion"])

    def test_rechaza_necesidad_sin_combinacion_compatible(self):
        solicitud = self.coordinador.solicitar(
            self.colonias["colonia-solicitante"]["id"],
            {"entrada": {"campos": ["imagen"]}, "salida": {"campos": ["vector_3d"]}},
            solicitud_id="sin-match",
        )
        resultado = self.coordinador.cooperar(solicitud)
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["motivo"], "sin_combinaciones_compatibles")
        self.assertTrue(any(x["evento"] == "rechazo" for x in self.coordinador.historial()))

    def test_coopera_transfiere_persiste_y_reutiliza_tras_reinicio(self):
        solicitante = self.colonias["colonia-solicitante"]["id"]
        solicitud = self.coordinador.solicitar(solicitante, self._contrato())
        resultado = self.coordinador.cooperar(solicitud)
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(len(resultado["proveedores"]), 2)
        self.assertTrue(resultado["transferencia"]["verificada"])
        self.assertTrue(resultado["ejecucion"]["paso_b"])

        # Reinicio: el artefacto se recupera desde el inventario persistente.
        habitat_reiniciado = Habitat(self.tmp.name, "cooperacion-autonoma-test")
        coordinador_reiniciado = CoordinadorCooperacion(habitat_reiniciado)
        reutilizacion = coordinador_reiniciado.reutilizar(
            solicitante, resultado["herramienta"],
            {"texto": "Factura pedido: R-77 unidades: 2 precio: 8,5"},
        )
        self.assertTrue(reutilizacion["ok"], reutilizacion)
        self.assertTrue(reutilizacion["salida"]["paso_b"])
        memoria = habitat_reiniciado._memoria(solicitante)
        lecciones = [x.get("leccion") for x in memoria["lecciones"]]
        self.assertTrue(any(
            isinstance(x, dict) and x.get("tipo") == "capacidad_cooperativa_reutilizada"
            for x in lecciones
        ))
        eventos = coordinador_reiniciado.historial()
        self.assertTrue(any(x["evento"] == "completada" for x in eventos))
        self.assertTrue(any(x["evento"] == "reutilizacion" for x in eventos))


if __name__ == "__main__":
    unittest.main()
