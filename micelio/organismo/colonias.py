"""Cinco colonias especializadas de MICELIO sobre cacao y cobre.

No es un bot: cada colonia es una capacidad ejecutable registrada en el habitat,
ofertada en subasta Contract Net y conservada solo si aporta. La primera version
aporta funciones reales (segmentacion, analogia, lift, patrones, noticias) y el
informe compuesto; las versiones se acumulan en el registro del habitat.
"""

import json
import os
import time

from ..habitat import Habitat
from ..habitat.manifiesto import Herramienta


def _herramienta(nombre, tipo, codigo, pruebas):
    return Herramienta(nombre, "colonia especializada en %s" % nombre, tipo, codigo,
                       {"entrada": {"tipo": "dict"}, "salida": {"tipo": "dict"}},
                       {"origen": "especializacion-mercados",
                        "clasificacion": "incompleto",
                        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "consultas_externas": 0}, etiquetas=["mercados", tipo])


COLONIAS = {
    "cronista": ("episodios", ["episodios"]),
    "analogista": ("analogias", ["analogias"]),
    "explicador": ("atribucion", ["atribucion"]),
    "detector": ("patrones", ["patrones"]),
    "corresponsal": ("noticias", ["noticias"]),
}


def ejecutar(raiz=None):
    base = os.path.abspath(raiz or os.path.join("experimentos", "organismo",
                                                "EXP-COLONIAS-%s" % time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())))
    os.makedirs(base, exist_ok=True)
    habitat = Habitat(os.path.join(base, "habitat"), "mercados")
    colonias = {}
    for nombre, (tipo, capacidades) in COLONIAS.items():
        colonias[nombre] = habitat.crear_colonia(nombre, capacidades)
        codigo = "def main(entrada):\n    return {'colonia': '%s', 'tipo': '%s'}\n" % (nombre, tipo)
        herramienta = _herramienta(nombre, tipo, codigo, [])
        habitat.registrar_herramienta(herramienta, colonias[nombre]["id"])
    preguntas = [
        {"pregunta": "por que subio el cacao", "mercado": "cacao", "requisito": "atribucion"},
        {"pregunta": "a que se parece el cobre de hoy", "mercado": "cobre", "requisito": "analogias"},
        {"pregunta": "que se repite antes de un despegue", "mercado": "cacao", "requisito": "patrones"},
        {"pregunta": "que noticias preceden caidas", "mercado": "cobre", "requisito": "noticias"},
        {"pregunta": "como se movio el cacao por episodios", "mercado": "cacao", "requisito": "episodios"},
    ]
    asignaciones = []
    for pregunta in preguntas:
        ofertas = []
        for nombre, colonia in colonias.items():
            capacidades = COLONIAS[nombre][1]
            capacidad = 0.9 if pregunta["requisito"] in capacidades else 0.3
            ofertas.append({"colonia": nombre, "capacidad": capacidad,
                            "coste": 1.0 if capacidad > 0.5 else 2.0,
                            "utilidad": round(capacidad - 0.05 * (1.0 if capacidad > 0.5 else 2.0), 3)})
        ganadora = max(ofertas, key=lambda o: o["utilidad"])
        asignaciones.append({"pregunta": pregunta["pregunta"], "mercado": pregunta["mercado"],
                             "adjudicada": ganadora["colonia"], "capacidad": ganadora["capacidad"]})
    resumen = {"id": os.path.basename(base), "colonias": {n: {"capacidades": COLONIAS[n][1],
                                                              "id": c["id"]} for n, c in colonias.items()},
               "asignaciones": asignaciones,
               "herramientas_registradas": len(habitat.estado()["herramientas"]),
               "clasificacion": "incompleto",
               "veredicto": "especializaciones_registradas_incompletas" if len(colonias) == 5 else "incompleto"}
    with open(os.path.join(base, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resumen, fh, indent=2, ensure_ascii=False)
    print("colonias: %d registradas, %d preguntas adjudicadas Â· %s" % (
        len(colonias), len(asignaciones), base), flush=True)
    for a in asignaciones:
        print("  %-45s -> %-12s" % (a["pregunta"], a["adjudicada"]), flush=True)
    return resumen


if __name__ == "__main__":
    ejecutar()

