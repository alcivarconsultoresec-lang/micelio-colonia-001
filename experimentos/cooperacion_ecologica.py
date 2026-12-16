"""Experimento A/B pareado: colonización sin y con cooperación ecológica.

Ejecutar:
    python -m experimentos.cooperacion_ecologica --semillas 10 --generaciones 40

Cada semilla usa el mismo entorno y configuración en ambos brazos. La única
diferencia es activar el puente cooperativo. Los artefactos y resúmenes quedan
en el directorio indicado; no se sobrescriben ejecuciones anteriores.
"""
import argparse
import json
import os
import statistics
import time

from micelio.colonizacion import ejecutar


def _config(seed, generaciones, cooperacion):
    return {
        "generaciones": generaciones,
        "tamano_colonia": 8,
        "max_colonias": 8,
        "habitat_inicial": "cuenca",
        "seed": seed,
        "reanudar": False,
        "capacidades": True,
        "mundo_abierto": True,
        "seleccion_intra": True,
        "diversidad": 0.6,
        "cooperacion_ecologica": cooperacion,
        "umbral_cooperacion": 0.35,
    }


def ejecutar_ab(semillas=10, generaciones=40, salida="experimentos/resultados/cooperacion-ecologica"):
    marca = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    raiz = os.path.join(salida, "AB-%s" % marca)
    os.makedirs(raiz, exist_ok=True)
    pares = []
    for seed in range(1, semillas + 1):
        control = ejecutar(_config(seed, generaciones, False),
                           base=os.path.join(raiz, "control-%03d" % seed))
        cooperativo = ejecutar(_config(seed, generaciones, True),
                               base=os.path.join(raiz, "cooperacion-%03d" % seed))
        pares.append({
            "seed": seed,
            "control": control,
            "cooperacion": cooperativo,
            "delta_aptitud": round(
                (cooperativo.get("aptitud_media_final") or 0)
                - (control.get("aptitud_media_final") or 0), 6),
            "delta_colonias": cooperativo["colonias_vivas"] - control["colonias_vivas"],
            "transferencias": cooperativo.get("transferencias_ecologicas", 0),
        })
    deltas = [p["delta_aptitud"] for p in pares]
    resultado = {
        "experimento": "AB-COOPERACION-ECOLOGICA-001",
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "semillas": semillas,
        "generaciones": generaciones,
        "variable_independiente": "cooperacion_ecologica",
        "control": "misma colonización con cooperación ecológica desactivada",
        "tratamiento": "necesidad -> descubrimiento -> oferta -> holdout -> feedback",
        "pares": pares,
        "resumen": {
            "aptitud_delta_media": round(statistics.mean(deltas), 6) if deltas else 0.0,
            "aptitud_delta_mediana": round(statistics.median(deltas), 6) if deltas else 0.0,
            "semillas_con_mejora": sum(1 for x in deltas if x > 0),
            "semillas_sin_cambio": sum(1 for x in deltas if x == 0),
            "semillas_con_empeora": sum(1 for x in deltas if x < 0),
            "transferencias_validadas": sum(p["transferencias"] for p in pares),
            "delta_colonias_media": round(statistics.mean(
                p["delta_colonias"] for p in pares), 4) if pares else 0.0,
        },
        "limite_inferencia": (
            "El resultado solo permite atribuir diferencias al interruptor de "
            "cooperación dentro de esta simulación/configuración. No demuestra "
            "generalización a otros entornos ni aprendizaje semántico abierto."
        ),
    }
    ruta = os.path.join(raiz, "resultado-ab.json")
    with open(ruta, "w", encoding="utf-8") as handle:
        json.dump(resultado, handle, indent=2, ensure_ascii=False)
    print(json.dumps({"resultado": ruta, "resumen": resultado["resumen"]},
                     indent=2, ensure_ascii=False))
    return resultado


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semillas", type=int, default=10)
    parser.add_argument("--generaciones", type=int, default=40)
    parser.add_argument("--salida", default="experimentos/resultados/cooperacion-ecologica")
    args = parser.parse_args(argv)
    ejecutar_ab(args.semillas, args.generaciones, args.salida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
