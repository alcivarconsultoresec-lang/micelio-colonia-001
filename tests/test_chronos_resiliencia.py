"""Resiliencia de CHRONOS: interrupción, recuperación, duplicados, leases,
transferencia de misión, error de comunicación recuperable y reinicio real.

Cubre los escenarios de la Directiva IV que faltaban:
1. Varias colonias solicitan el mismo recurso sin duplicar la propiedad.
2. Una misión se transfiere a otra colonia (cambia el dueño).
3. Un error de comunicación recuperable se reintenta sin duplicar efectos.
4. Diario y planificador se releen tras reiniciar el proceso.
"""

import json
import os
import shutil
import subprocess
import sys
import unittest

from micelio.habitat import chronos

RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR_TMP = os.path.join(RAIZ_REPO, ".test-tmp", "chronos-res")

GUION_REINICIO = r'''
import json
import os
import sys

from micelio.habitat import chronos

raiz = sys.argv[1]
diario = chronos.Diario(os.path.join(raiz, "diario.jsonl"))
efectos = []
resultado = chronos._correr_mision_chronos(
    diario, "m-1", {"cantidad": 2, "precio": 5.0}, efectos)
planificador = chronos.Planificador(os.path.join(raiz, "programadas.json"))
recurso = chronos.Recurso(os.path.join(raiz, "recurso.json"), ttl=1000.0)
print(json.dumps({
    "completada": resultado["completada"],
    "efectos": resultado["efectos"],
    "repeticiones": diario.repeticiones,
    "vencidas": sorted(planificador.vencidas(150.0)),
    "dueno": recurso.propietario(ahora=150.0),
    "mision": recurso.estado().get("mision"),
    "pasos": len(diario.pasos("m-1")),
}, ensure_ascii=False))
'''


class TestChronosResiliencia(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(DIR_TMP, ignore_errors=True)
        os.makedirs(DIR_TMP, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(DIR_TMP, ignore_errors=True)

    # -- escenarios previos (se conservan para no perder cobertura) --------
    def test_interrupcion_y_recuperacion_no_duplica(self):
        diario = chronos.Diario(os.path.join(DIR_TMP, "d.jsonl"))
        efectos = []
        entrada = {"cantidad": 2, "precio": 5.0}
        self.assertFalse(chronos._correr_mision_chronos(
            diario, "m", entrada, efectos, caer_en="validar")["completada"])
        fin = chronos._correr_mision_chronos(diario, "m", entrada, efectos)
        self.assertTrue(fin["completada"])
        self.assertEqual(diario.repeticiones, 1)
        self.assertTrue(chronos._correr_mision_chronos(
            diario, "m", entrada, efectos)["completada"])

    def test_lease_expirado_y_liberado(self):
        ruta = os.path.join(DIR_TMP, "owner.json")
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
        prog = chronos.Planificador(os.path.join(DIR_TMP, "p.json"))
        prog.programar("t1", 10.0)
        prog.programar("t2", 20.0)
        releido = chronos.Planificador(os.path.join(DIR_TMP, "p.json"))
        self.assertEqual(releido.vencidas(15.0), ["t1"])

    # -- (1) varias colonias piden el mismo recurso ------------------------
    def test_recurso_varias_colonias_sin_duplicar(self):
        ruta = os.path.join(DIR_TMP, "recurso.json")
        recurso = chronos.Recurso(ruta, "impresora", ttl=10.0)
        solicitudes = [recurso.adquirir(colonia, mision="m-1", ahora=100.0)
                       for colonia in ("a", "b", "c")]
        self.assertEqual(solicitudes, [True, False, False])
        self.assertEqual(recurso.propietario(ahora=100.0), "a")
        self.assertEqual(recurso.estado()["colonia"], "a")
        self.assertEqual(recurso.estado()["mision"], "m-1")
        self.assertEqual(recurso.estado()["otorgamientos"], 1)
        self.assertEqual(len(recurso.historial()), 1)

        # La dueña renueva sin duplicar el otorgamiento.
        self.assertTrue(recurso.renovar("a", mision="m-1", ahora=101.0))
        self.assertEqual(recurso.propietario(ahora=101.0), "a")
        self.assertEqual(recurso.estado()["otorgamientos"], 1)
        self.assertEqual(len(recurso.historial()), 1)

        # Al expirar el lease, otra colonia puede adquirirlo.
        self.assertIsNone(recurso.propietario(ahora=120.0))
        self.assertTrue(recurso.adquirir("b", mision="m-1", ahora=121.0))
        self.assertEqual(recurso.propietario(ahora=121.0), "b")
        self.assertEqual(recurso.estado()["otorgamientos"], 2)

        # Persistencia: una instancia nueva ve al mismo dueño.
        releido = chronos.Recurso(ruta, "impresora", ttl=10.0)
        self.assertEqual(releido.propietario(ahora=121.0), "b")

    # -- (2) transferencia de misión: cambia el dueño ----------------------
    def test_transferencia_de_mision_cambia_dueno(self):
        ruta = os.path.join(DIR_TMP, "mision.json")
        recurso = chronos.Recurso(ruta, "mision-m-1", ttl=10.0)
        self.assertTrue(recurso.adquirir("a", mision="m-1", ahora=100.0))
        self.assertTrue(recurso.transferir("b", mision="m-1", ahora=101.0))
        self.assertEqual(recurso.propietario(ahora=101.0), "b")
        self.assertEqual(recurso.estado()["mision"], "m-1")
        self.assertFalse(recurso.adquirir("a", mision="m-1", ahora=102.0))
        self.assertTrue(recurso.renovar("b", mision="m-1", ahora=103.0))

        eventos = [evento["evento"] for evento in recurso.historial()]
        self.assertEqual(eventos, ["adquisicion", "transferencia"])
        self.assertEqual(recurso.historial()[-1]["desde"], "a")
        self.assertEqual(recurso.historial()[-1]["colonia"], "b")

        # Transferir al mismo dueño es renovar, no duplicar el evento.
        self.assertTrue(recurso.transferir("b", mision="m-1", ahora=104.0))
        self.assertEqual(len(recurso.historial()), 2)

        # Sin dueño vigente no hay transferencia posible.
        self.assertFalse(recurso.transferir("c", mision="m-1", ahora=200.0))

        # Persistencia: una instancia nueva ve el dueño transferido.
        releido = chronos.Recurso(ruta, "mision-m-1", ttl=10.0)
        self.assertEqual(releido.propietario(ahora=104.0), "b")
        self.assertEqual(releido.estado()["mision"], "m-1")

    # -- (3) error de comunicación recuperable ----------------------------
    def test_error_comunicacion_recuperable_se_reintenta(self):
        intentos = {"n": 0}

        def enviar():
            intentos["n"] += 1
            if intentos["n"] < 3:
                raise chronos.ErrorComunicacion("timeout temporal")
            return {"entregado": True}

        resultado = chronos.reintentar_comunicacion(
            enviar, intentos=3, espera=0.0)
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["intentos"], 3)
        self.assertEqual(resultado["valor"], {"entregado": True})

        # Un error no recuperable no se oculta: se propaga.
        def roto():
            raise ValueError("fallo de programación")

        with self.assertRaises(ValueError):
            chronos.reintentar_comunicacion(roto, intentos=3)

        # Si se agotan los intentos, se informa honestamente.
        def siempre_falla():
            raise chronos.ErrorComunicacion("sin enlace")

        agotado = chronos.reintentar_comunicacion(
            siempre_falla, intentos=2, espera=0.0)
        self.assertFalse(agotado["ok"])
        self.assertEqual(agotado["intentos"], 2)
        self.assertIn("sin enlace", agotado["error"])

        # El reintento no duplica el paso en el diario.
        diario = chronos.Diario(os.path.join(DIR_TMP, "diario-com.jsonl"))
        efectos = []
        llamadas = {"n": 0}

        def paso_red():
            llamadas["n"] += 1
            if llamadas["n"] == 1:
                raise chronos.ErrorComunicacion("timeout de red")
            return {"ack": True}

        recuperado = chronos.reintentar_comunicacion(
            paso_red, intentos=3, espera=0.0)
        valor = diario.ejecutar("m-com", "notificar",
                                lambda: recuperado["valor"], efectos)
        self.assertEqual(valor, {"ack": True})
        self.assertEqual(efectos, ["notificar"])
        self.assertEqual(len(diario.pasos("m-com")), 1)
        self.assertEqual(diario.repeticiones, 0)

    # -- (4) persistencia tras reiniciar el proceso ----------------------
    def test_persistencia_tras_reiniciar_proceso(self):
        diario = chronos.Diario(os.path.join(DIR_TMP, "diario.jsonl"))
        diario.registrar("m-1", "calcular", {"total": 10.0})
        planificador = chronos.Planificador(
            os.path.join(DIR_TMP, "programadas.json"))
        planificador.programar("m-1", 100.0)
        planificador.programar("m-2", 300.0)
        recurso = chronos.Recurso(os.path.join(DIR_TMP, "recurso.json"),
                                  ttl=1000.0)
        self.assertTrue(recurso.adquirir("a", mision="m-1", ahora=100.0))

        entorno = os.environ.copy()
        previo = entorno.get("PYTHONPATH")
        entorno["PYTHONPATH"] = (RAIZ_REPO if not previo
                                 else RAIZ_REPO + os.pathsep + previo)
        entorno["PYTHONIOENCODING"] = "utf-8"
        proceso = subprocess.run(
            [sys.executable, "-c", GUION_REINICIO, DIR_TMP],
            cwd=RAIZ_REPO, env=entorno, capture_output=True, text=True,
            timeout=120)
        self.assertEqual(
            proceso.returncode, 0,
            "el proceso de reinicio falló: %s" % proceso.stderr)
        datos = json.loads(proceso.stdout.strip().splitlines()[-1])

        # El proceso nuevo releyó el diario, saltó "calcular" y terminó.
        self.assertTrue(datos["completada"])
        self.assertEqual(datos["efectos"],
                         ["validar", "formatear", "persistir", "confirmar"])
        self.assertEqual(datos["repeticiones"], 1)
        self.assertEqual(datos["pasos"], 5)
        # También releyó el planificador y la propiedad del recurso.
        self.assertEqual(datos["vencidas"], ["m-1"])
        self.assertEqual(datos["dueno"], "a")
        self.assertEqual(datos["mision"], "m-1")

        # Y el proceso original ve lo que escribió el proceso reiniciado.
        diario_releido = chronos.Diario(os.path.join(DIR_TMP, "diario.jsonl"))
        self.assertTrue(diario_releido.completado("m-1", "confirmar"))
        self.assertEqual(len(diario_releido.pasos("m-1")), 5)
        planificador_releido = chronos.Planificador(
            os.path.join(DIR_TMP, "programadas.json"))
        self.assertEqual(planificador_releido.vencidas(150.0), ["m-1"])


if __name__ == "__main__":
    unittest.main()
