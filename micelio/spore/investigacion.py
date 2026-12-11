"""Investigacion causal del aprendizaje de la primera espora.

Fases: autopsia instrumentada, hipotesis separadas y seleccion de conocimiento.
No reutiliza escenarios de evaluacion para entrenar.
"""

import argparse
import json
import os
import statistics

from ..game001.escenarios import FAMILIAS
from ..game001.features import estado as estado_base
from ..lab.estadistica import bootstrap_diferencias
from .entorno import EntornoEspora
from .espora import Espora

FAMILIAS_EVAL = list(FAMILIAS)[:3]
SEMILLAS_EVAL = list(range(1000, 1010))


def _estado_rico(obs):
    """H3: estado con mas contexto (base + caja y no realizado discretizados)."""
    base = estado_base(obs)
    equidad = max(obs["equity"], 1e-9)
    caja = 0 if abs(obs["cash"] / equidad - 1) < 0.01 else 1
    pos = obs["position"]
    unreal = 0 if pos is None else (1 if pos["unrealized"] > 0 else -1)
    return "%s|caja%d|unreal%d" % (base, caja, unreal)


def episodio(espora, familia, seed, aprender=True, estado_fn=estado_base, escala=1.0):
    env = EntornoEspora(familia, seed)
    registro = {"recompensas": [], "acciones": [], "estados": set(),
                "td_pos": 0, "td_neg": 0, "elecciones": 0}
    while not env.game.done:
        estado, legales = env.percibir()
        if estado_fn is not estado_base:
            estado = estado_fn(env.obs)
        accion, motivo = espora.decidir(estado, legales)
        registro["elecciones"] += 1
        siguiente, legales2, recompensa, terminado = env.actuar(accion)
        if estado_fn is not estado_base:
            siguiente = estado_fn(env.obs)
        if aprender and espora.aprendizaje:
            antes = espora.q.get(estado, {}).get(accion, 0.0)
            espora.aprender(estado, accion, recompensa * escala, siguiente, legales2, terminado)
            despues = espora.q.get(estado, {}).get(accion, 0.0)
            if despues > antes:
                registro["td_pos"] += 1
            elif despues < antes:
                registro["td_neg"] += 1
        registro["recompensas"].append(recompensa)
        registro["acciones"].append(accion)
        registro["estados"].add(estado)
    resultado = env.resultado()
    resultado.update({"rewards": sum(registro["recompensas"]),
                      "n_estados": len(registro["estados"]),
                      "td_pos": registro["td_pos"], "td_neg": registro["td_neg"],
                      "acciones": registro["acciones"]})
    return resultado


def entrenar(espora, episodios, semilla_base, estado_fn=estado_base, escala=1.0):
    familias = list(FAMILIAS)
    historial = []
    for i in range(1, episodios + 1):
        familia = familias[(i + semilla_base) % len(familias)]
        r = episodio(espora, familia, semilla_base * 1000 + i, aprender=True,
                     estado_fn=estado_fn, escala=escala)
        historial.append({"episodio": i, "equidad": r["equidad"],
                          "rewards": r["rewards"], "n_estados": r["n_estados"],
                          "td_pos": r["td_pos"], "td_neg": r["td_neg"]})
    return historial


def evaluar(espora, estado_fn=estado_base):
    valores = []
    modo = espora.aprendizaje
    espora.aprendizaje = False
    for familia in FAMILIAS_EVAL:
        for seed in SEMILLAS_EVAL:
            r = episodio(espora, familia, seed, aprender=False, estado_fn=estado_fn)
            valores.append(r["equidad"])
    espora.aprendizaje = modo
    return valores


def accion_frecuente(historial):
    from collections import Counter
    c = Counter()
    for h in historial:
        c.update(h.get("acciones", []))
    total = sum(c.values()) or 1
    return {k: round(v / total, 3) for k, v in c.most_common()}


class EntrenadorConSeleccion:
    """H4: conserva una politica solo si mejora la validacion (semillas 900+)."""

    def __init__(self, semilla, alfa=0.15, epsilon=0.2, estado_fn=estado_base):
        self.espora = Espora(semilla=semilla, alfa=alfa, epsilon=epsilon, aprendizaje=True)
        self.estado_fn = estado_fn
        self.mejor_q = None
        self.mejor_score = None
        self.lineaje = []

    def _validar(self):
        modo = self.espora.aprendizaje
        self.espora.aprendizaje = False
        valores = []
        for familia in FAMILIAS_EVAL:
            for seed in range(900, 905):
                valores.append(episodio(self.espora, familia, seed, aprender=False,
                                        estado_fn=self.estado_fn)["equidad"])
        self.espora.aprendizaje = modo
        return statistics.mean(valores)

    def entrenar(self, episodios, semilla_base, cada=20):
        familias = list(FAMILIAS)
        for i in range(1, episodios + 1):
            familia = familias[(i + semilla_base) % len(familias)]
            episodio(self.espora, familia, semilla_base * 1000 + i, aprender=True,
                     estado_fn=self.estado_fn)
            if i % cada == 0:
                score = self._validar()
                if self.mejor_score is None or score > self.mejor_score:
                    self.mejor_score = score
                    self.mejor_q = {k: dict(v) for k, v in self.espora.q.items()}
                    self.lineaje.append({"episodio": i, "score": round(score, 4),
                                         "accion": "conservada"})
                else:
                    self.lineaje.append({"episodio": i, "score": round(score, 4),
                                         "accion": "rechazada"})
        if self.mejor_q is not None:
            self.espora.q = {k: dict(v) for k, v in self.mejor_q.items()}
        return self


def investigar(entrenamientos=2, episodios=120, salida=".runs/investigacion"):
    os.makedirs(salida, exist_ok=True)
    resultados = {}

    # FASE 2: autopsia A (aprende) vs B (congelada), mismo presupuesto
    a = Espora(semilla=1, aprendizaje=True)
    b = Espora(semilla=1, aprendizaje=False)
    hist_a = entrenar(a, episodios, 1)
    hist_b = entrenar(b, episodios, 1)
    resultados["autopsia"] = {
        "actualizaciones_a": a.actualizaciones, "actualizaciones_b": b.actualizaciones,
        "td_pos": sum(h["td_pos"] for h in hist_a),
        "td_neg": sum(h["td_neg"] for h in hist_a),
        "estados_unicos_a": len(a.q), "estados_unicos_b": len(b.q),
        "acciones_a": accion_frecuente(hist_a), "acciones_b": accion_frecuente(hist_b),
        "evolucion_equidad": [round(h["equidad"], 2) for h in hist_a[::max(1, episodios // 10)]],
        "eval_inicial_a": statistics.mean(evaluar(a)),
        "eval_b": statistics.mean(evaluar(b)),
    }

    # FASE 3: hipotesis separadas, cada una A vs control congelado
    def prueba(nombre, alfa=0.15, epsilon=0.2, escala=1.0, estado_fn=estado_base,
               seleccion=False):
        medias_a, medias_b = [], []
        for semilla in range(1, entrenamientos + 1):
            control = Espora(semilla=semilla, aprendizaje=False)
            entrenar(control, episodios, semilla)
            if seleccion:
                entren = EntrenadorConSeleccion(semilla, alfa, epsilon, estado_fn)
                entren.entrenar(episodios, semilla)
                a = entren.espora
                lineaje = entren.lineaje
            else:
                a = Espora(semilla=semilla, alfa=alfa, epsilon=epsilon, aprendizaje=True)
                entrenar(a, episodios, semilla, estado_fn=estado_fn, escala=escala)
                lineaje = []
            eval_a = statistics.mean(evaluar(a, estado_fn))
            eval_b = statistics.mean(evaluar(control, estado_fn))
            medias_a.append(eval_a); medias_b.append(eval_b)
        difs = [x - y for x, y in zip(medias_a, medias_b)]
        bs = bootstrap_diferencias(difs)
        return {"nombre": nombre, "media_a": statistics.mean(medias_a),
                "media_b": statistics.mean(medias_b), "delta": statistics.mean(difs),
                "ic95": bs.get("ic95"), "p_bilateral": bs.get("p_bilateral"),
                "lineaje": locals().get("lineaje", [])}

    resultados["hipotesis"] = {
        "H0_base": prueba("H0_base"),
        "H1_recompensa_escalada": prueba("H1_recompensa_escalada", escala=0.1),
        "H2_alfa_bajo": prueba("H2_alfa_bajo", alfa=0.02, epsilon=0.2),
        "H2_epsilon_bajo": prueba("H2_epsilon_bajo", alfa=0.05, epsilon=0.03),
        "H3_estado_rico": prueba("H3_estado_rico", alfa=0.05, epsilon=0.2,
                                 estado_fn=_estado_rico),
        "H4_seleccion": prueba("H4_seleccion", alfa=0.15, epsilon=0.2, seleccion=True),
    }
    with open(os.path.join(salida, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(resultados, fh, indent=2, ensure_ascii=False, default=str)
    print(json.dumps({k: (v if k == "autopsia" else {
        n: {kk: vv for kk, vv in d.items() if kk != "lineaje"}
        for n, d in v.items()}) for k, v in resultados.items()}, ensure_ascii=False, indent=2))
    return resultados


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrenamientos", type=int, default=2)
    parser.add_argument("--episodios", type=int, default=120)
    parser.add_argument("--salida", default=".runs/investigacion")
    args = parser.parse_args()
    investigar(args.entrenamientos, args.episodios, args.salida)
