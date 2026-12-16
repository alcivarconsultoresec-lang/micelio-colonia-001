"""Verifica el panel HTTP sin instalar Gymnasium ni iniciar Docker."""

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from micelio.habitat_externo.servicio import _Handler


class HabitatServicioTests(unittest.TestCase):
    def setUp(self):
        self.salida = tempfile.TemporaryDirectory()
        raiz = Path(self.salida.name)
        (raiz / "estado.json").write_text(json.dumps({
            "corriendo": True,
            "fase": "aprendizaje",
            "identidad": "espora-http-1",
            "habitat": {"nombre": "CartPole"},
            "episodios": 3,
            "pasos": 50,
            "errores": 0,
        }), encoding="utf-8")
        (raiz / "tablero.html").write_text(
            '<meta http-equiv="refresh" content="3"><h1>MICELIO vivo</h1>',
            encoding="utf-8",
        )
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.servidor.salida = self.salida.name
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()
        self.base = "http://127.0.0.1:%d" % self.servidor.server_port

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.hilo.join(timeout=2)
        self.salida.cleanup()

    def test_health_expone_estado_real_persistido(self):
        with urlopen(self.base + "/health", timeout=3) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
        self.assertEqual(datos["estado"], "ejecutando")
        self.assertEqual(datos["fase"], "aprendizaje")
        self.assertEqual(datos["pasos"], 50)
        self.assertEqual(datos["identidad"], "espora-http-1")

    def test_raiz_sirve_panel_sin_cache(self):
        with urlopen(self.base + "/", timeout=3) as respuesta:
            pagina = respuesta.read().decode("utf-8")
            self.assertIn("no-store", respuesta.headers.get("Cache-Control", ""))
        self.assertIn("MICELIO vivo", pagina)
        self.assertIn('http-equiv="refresh"', pagina)

    def test_ruta_ajena_responde_404(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base + "/desconocido", timeout=3)
        self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
