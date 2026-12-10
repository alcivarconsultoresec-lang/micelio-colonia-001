"""Estadistica: bootstrap, Holm, tamanos de efecto y distribuciones."""

import random
import statistics


def media(valores):
    return sum(valores) / max(1, len(valores))


def resumen(valores):
    if not valores:
        return {"n": 0}
    orden = sorted(valores)
    return {"n": len(orden), "media": media(orden), "mediana": statistics.median(orden),
            "sd": statistics.pstdev(orden) if len(orden) > 1 else 0.0,
            "p10": orden[int(0.10 * (len(orden) - 1))],
            "p90": orden[int(0.90 * (len(orden) - 1))]}


def bootstrap_diferencias(difs, remuestreos=4000, semilla=7):
    if len(difs) < 3:
        return {"n": len(difs), "media": media(difs) if difs else 0.0,
                "ic95": [None, None]}
    rng = random.Random(semilla)
    medias = sorted(media([rng.choice(difs) for _ in difs]) for _ in range(remuestreos))
    cola_neg = sum(1 for m in medias if m <= 0) / len(medias)
    cola_pos = sum(1 for m in medias if m >= 0) / len(medias)
    p_bilateral = min(1.0, 2 * min(cola_neg, cola_pos))
    return {"n": len(difs), "media": media(difs),
            "ic95": [medias[int(0.025 * len(medias))],
                     medias[int(0.975 * len(medias)) - 1]],
            "p_bilateral": p_bilateral, "remuestreos": remuestreos}


def holm(p_valores):
    """Holm-Bonferroni: devuelve p ajustados en el mismo orden."""
    m = len(p_valores)
    ordenados = sorted(enumerate(p_valores), key=lambda x: x[1])
    ajustados = [0.0] * m
    anterior = 0.0
    for rango, (indice, p) in enumerate(ordenados):
        valor = min(1.0, (m - rango) * p)
        anterior = max(anterior, valor)
        ajustados[indice] = anterior
    return ajustados


def tamano_efecto(difs):
    if len(difs) < 2:
        return 0.0
    sd = statistics.pstdev(difs)
    return media(difs) / sd if sd else 0.0
