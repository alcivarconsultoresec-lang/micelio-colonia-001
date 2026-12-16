"""Experimento reproducible de cooperación con semillas reales y tareas nuevas.

Compara baseline de paso directo, capacidad individual y pipeline cooperativo
sobre un banco generado por semillas explícitas. No usa red ni servicios pagos.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time

from . import Habitat, observatorio, programador
from .cooperacion import CoordinadorCooperacion


def generar_casos(semillas=10, casos_por_semilla=3):
    """Genera tareas balanceadas y reproducibles para tres clases semánticas."""
    categorias = {
        "factura": ("Factura", "IVA", "comprobante"),
        "pedido": ("Pedido", "envio", "entrega"),
        "incidencia": ("Error", "fallo", "averia"),
    }
    ruido = ("documento", "registro", "cliente", "archivo", "nota")
    casos = []
    for semilla in range(semillas):
        rng = random.Random(semilla)
        orden = list(categorias)
        rng.shuffle(orden)
        for indice in range(casos_por_semilla):
            categoria = orden[indice % len(orden)]
            palabras = list(categorias[categoria])
            rng.shuffle(palabras)
            extra = rng.choice(ruido)
            referencia = "%02d-%03d-%04d" % (
                semilla, indice, rng.randrange(1000, 10000)
            )
            texto = "%s %s %s referencia %s %s" % (
                palabras[0], palabras[1], palabras[2], referencia, extra
            )
            casos.append({
                "semilla": semilla,
                "entrada": {"texto": texto},
                "esperado": {"etiqueta": "etiqueta:" + categoria},
            })
    return casos


def _crear_habitat(raiz):
    habitat = Habitat(raiz, "experimento-cooperacion-semillas")
    definiciones = (
        ("lectora", "extraccion", programador.programar_extractor),
        ("formateadora", "formateo", programador.programar_formateador),
        ("clasificadora", "clasificacion", programador.programar_clasificador),
        ("etiquetadora", "etiquetado", programador.programar_etiquetador),
        ("solicitante", "integracion", None),
    )
    colonias = {}
    for nombre, especialidad, fabrica in definiciones:
        colonia = habitat.crear_colonia(nombre, [especialidad])
        colonias[nombre] = colonia
        if fabrica:
            herramienta = fabrica(colonia["id"])
            habitat.registrar_herramienta(herramienta, colonia["id"])
    return habitat, colonias


def ejecutar(raiz=None, semillas=10, casos_por_semilla=3):
    if semillas < 1 or casos_por_semilla < 1:
        raise ValueError("semillas y casos_por_semilla deben ser >= 1")
    if raiz is None:
        raiz = os.path.join(".runs", "cooperacion-semillas")
    inicio = time.perf_counter()
    os.makedirs(raiz, exist_ok=True)
    habitat, colonias = _crear_habitat(raiz)
    coordinador = CoordinadorCooperacion(habitat)
    solicitud = coordinador.solicitar(
        colonias["solicitante"]["id"],
        {"entrada": {"tipo": "dict", "campos": ["texto"]},
         "salida": {"tipo": "dict", "campos": ["paso_a", "paso_b", "comunes"]}},
        solicitud_id="experimento-cooperacion-001",
    )
    ofertas = coordinador.descubrir()
    candidatos = coordinador.candidatos(solicitud)
    resultado = coordinador.cooperar(solicitud)
    if not resultado.get("ok"):
        raise RuntimeError("cooperación no completada: %s" % resultado)
    casos = generar_casos(semillas, casos_por_semilla)
    repetidos = generar_casos(semillas, casos_por_semilla)
    banco_reproducible = casos == repetidos
    serializado = json.dumps(casos, ensure_ascii=False, sort_keys=True)
    huella = hashlib.sha256(serializado.encode("utf-8")).hexdigest()
    evaluacion = coordinador.evaluar(solicitud, resultado, casos)
    condiciones = {
        "01_cinco_colonias": len(colonias) == 5,
        "02_cuatro_especialidades_con_capacidad": len(ofertas) == 4,
        "03_mas_de_una_combinacion": len(candidatos) >= 2,
        "04_proveedores_distintos": len(set(resultado["proveedores"])) == 2,
        "05_banco_generado_por_semillas": len(casos) == semillas * casos_por_semilla,
        "06_banco_reproducible": banco_reproducible,
        "07_oraculo_independiente": evaluacion.get("oraculo_independiente", False),
        "08_cooperacion_supera_baseline": evaluacion.get("mejora_vs_baseline", False),
        "09_cooperacion_supera_individual": evaluacion.get("mejora_vs_individual", False),
        "10_retencion_persistente": evaluacion.get("retencion_comprobada", False),
        "11_sin_fallos_cooperativos": evaluacion.get("cooperativo", {}).get("fallos") == 0,
        "12_sin_fallos_retencion": evaluacion.get("retencion", {}).get("fallos") == 0,
    }
    cumplidas = sum(bool(x) for x in condiciones.values())
    registro = {
        "version": 1,
        "experimento": "cooperacion_autonoma_semillas",
        "veredicto": (
            "cooperacion_consistente_en_banco_sintetico"
            if cumplidas == len(condiciones) else "cooperacion_parcial"
        ),
        "configuracion": {
            "semillas": semillas, "casos_por_semilla": casos_por_semilla,
            "total_casos": len(casos), "generador": "random.Random(seed)",
            "red": False, "coste_externo_usd": 0.0,
        },
        "colonias": {k: v["id"] for k, v in colonias.items()},
        "proveedores_seleccionados": resultado["proveedores"],
        "herramienta": resultado["herramienta"],
        "hash_banco": huella,
        "evaluacion": evaluacion,
        "condiciones": condiciones,
        "cumplidas": cumplidas,
        "total_condiciones": len(condiciones),
        "duracion_s": round(time.perf_counter() - inicio, 3),
        "limites": [
            "banco sintético de clasificación de documentos",
            "no demuestra generalización fuera de las tareas y contratos probados",
            "semillas reproducibles, sin inferencia estadística de población real",
        ],
    }
    ruta = os.path.join(raiz, "resultado.json")
    with open(ruta, "w", encoding="utf-8") as handle:
        json.dump(registro, handle, indent=2, ensure_ascii=False)
    dashboard = os.path.join(raiz, "observatorio.html")
    observatorio.generar(habitat.estado(), dashboard)
    registro["archivo"] = ruta
    registro["observatorio"] = dashboard
    return registro


if __name__ == "__main__":
    resultado = ejecutar()
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
