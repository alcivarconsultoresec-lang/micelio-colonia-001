"""Orden 4: exploracion autonoma con mapa, curiosidad, objetivos e hipotesis.

La espora descubre su habitat, formula objetivos desde sus incertidumbres, ejecuta
experimentos, actualiza el mapa y conserva el conocimiento entre reinicios.
"""

import argparse
import json
import math
import os
import random
import statistics
import time

from .contrato import ActionRequest, validar_descriptor
from .gym_adapter import GymnasiumHabitatAdapter, discretizar

MISION = "descubrir el habitat, reducir incertidumbre y mantener el equilibrio"
ACCIONES = (0, 1)


class MapaHabitat:
    """Conocimiento adquirido: estados, acciones, transiciones y su certeza."""

    def __init__(self, datos=None):
        self.estados = datos or {}

    def estado(self, clave):
        return self.estados.setdefault(str(clave), {
            "visitas": 0, "acciones": {}, "estado": "desconocido"})

    def registrar(self, s, a, r, s2, terminado):
        e = self.estado(s)
        e["visitas"] += 1
        info = e["acciones"].setdefault(str(a), {"n": 0, "suma_r": 0.0,
                                                 "transiciones": {}})
        info["n"] += 1
        info["suma_r"] += r
        info["transiciones"][str(s2)] = info["transiciones"].get(str(s2), 0) + 1
        e["estado"] = "verificado"
        e2 = self.estado(s2)
        e2["estado"] = ("verificado" if s2 == s else "conocido")
        if e2["visitas"] == 0:
            e2["visitas"] = 1  # observado como sucesor aunque no fuera origen
        if terminado:
            self.estado(s2)["estado"] = "verificado"

    def incertidumbre(self, s):
        e = self.estado(s)
        return sum(1 for a in ACCIONES if str(a) not in e["acciones"]) + (
            1.0 / (1 + e["visitas"]))

    def cobertura(self, posibles):
        conocidos = sum(1 for e in self.estados.values() if e["visitas"] > 0)
        return {"conocidos": conocidos, "posibles": posibles,
                "fraccion": round(min(1.0, conocidos / posibles), 4)}

    def serializar(self):
        return {"estados": self.estados}

    @classmethod
    def cargar(cls, ruta):
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                return cls(json.load(fh).get("estados", {}))
        return cls()

    def guardar(self, ruta):
        with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.serializar(), fh, ensure_ascii=False)
        os.replace(ruta + ".tmp", ruta)


class ExploradorAutonomo:
    def __init__(self, salida=".runs/autonomo", semilla=7, curiosidad=True,
                 presupuesto_pasos=5000, deps=".deps", habitat_factory=None,
                 checkpoint_pasos=50):
        self.salida = salida
        os.makedirs(salida, exist_ok=True)
        self.curiosidad = curiosidad
        self.presupuesto = presupuesto_pasos
        self.checkpoint_pasos = max(1, int(checkpoint_pasos))
        self.estado = self._cargar_estado()
        self.estado["presupuesto_pasos"] = self.presupuesto
        self.estado["checkpoint_pasos"] = self.checkpoint_pasos
        self.identidad = self.estado.get("identidad") or "espora-exp-%d" % (
            int(time.time() * 1000) % 1000000)
        self.estado["identidad"] = self.identidad
        self.mapa = MapaHabitat.cargar(os.path.join(salida, "mapa.json"))
        self.q = self._cargar_q()
        self.habitat_factory = habitat_factory or (lambda: GymnasiumHabitatAdapter(
            "CartPole-v1", deps, semilla
        ))
        self._conectar_habitat()
        self.rng = random.Random(semilla)
        self.objetivos = self.estado.get("objetivos", [])
        self.hipotesis = self.estado.get("hipotesis", [])
        self.descubrimientos = self.estado.get("descubrimientos", [])
        self.historial_retornos = self.estado.get("historial_retornos", [])

    # ------------------------------------------------------------ persistencia
    def _cargar_estado(self):
        base = {"identidad": None, "mision": MISION, "episodios": 0,
                "episodios_iniciados": 0, "pasos": 0,
                "errores": 0, "curiosidad": self.curiosidad,
                "presupuesto_pasos": self.presupuesto, "objetivos": [],
                "hipotesis": [], "descubrimientos": [], "historial_retornos": [],
                "corriendo": False, "recurso_segundos": 0.0}
        if os.path.exists(os.path.join(self.salida, "estado.json")):
            with open(os.path.join(self.salida, "estado.json"), "r", encoding="utf-8") as fh:
                base.update(json.load(fh))
        return base

    def _ruta(self, nombre):
        return os.path.join(self.salida, nombre)

    def _conectar_habitat(self):
        self.habitat = self.habitat_factory()
        self.manifiesto = self.habitat.descubrir()
        problemas = validar_descriptor(self.manifiesto)
        if problemas:
            self.habitat.cerrar()
            raise RuntimeError("Manifiesto de hábitat inválido: " + "; ".join(problemas))
        self.estado["habitat"] = self.manifiesto.a_dict()

    def _cargar_q(self):
        ruta = self._ruta("espora.json")
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                return {k: {int(a): float(v) for a, v in fila.items()}
                        for k, fila in json.load(fh).get("q", {}).items()}
        return {}

    def _fila(self, clave):
        return self.q.setdefault(str(clave), {0: 0.0, 1: 0.0})

    def guardar(self):
        self._persistir_estado()
        self._dashboard()

    def _persistir_estado(self):
        self.estado["objetivos"] = self.objetivos
        self.estado["hipotesis"] = self.hipotesis
        self.estado["descubrimientos"] = self.descubrimientos
        self.estado["historial_retornos"] = self.historial_retornos[-100:]
        with open(self._ruta("estado.json") + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.estado, fh, ensure_ascii=False)
        os.replace(self._ruta("estado.json") + ".tmp", self._ruta("estado.json"))
        with open(self._ruta("espora.json") + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"identidad": self.identidad, "q": self.q}, fh)
        os.replace(self._ruta("espora.json") + ".tmp", self._ruta("espora.json"))
        self.mapa.guardar(self._ruta("mapa.json"))

    # ------------------------------------------------------------ curiosidad
    def _decidir(self, clave):
        fila = self._fila(clave)
        if self.curiosidad:
            mejor = None
            for a in ACCIONES:
                e = self.mapa.estado(clave)
                n = e["acciones"].get(str(a), {}).get("n", 0)
                bono = 1.0 / math.sqrt(1 + n)
                valor = fila[a] + bono
                if mejor is None or valor > mejor[0]:
                    mejor = (valor, a, "curiosidad")
            return mejor[1], mejor[2]
        return max(ACCIONES, key=lambda a: (fila[a], a)), "explotacion"

    def _aprender(self, clave, a, r, clave2, terminado):
        fila = self._fila(clave)
        objetivo = r
        if self.curiosidad:
            n = self.mapa.estado(clave)["acciones"].get(str(a), {}).get("n", 0)
            objetivo += 0.1 / math.sqrt(1 + n)
        if not terminado:
            objetivo += 0.99 * max(self._fila(clave2).values())
        fila[a] += 0.1 * (objetivo - fila[a])

    # --------------------------------------------------------------- objetivos
    def _formular_objetivos(self, clave):
        e = self.mapa.estado(clave)
        nuevos = []
        for a in ACCIONES:
            if str(a) not in e["acciones"]:
                nuevos.append({"objetivo": "probar accion %d en estado nuevo" % a,
                               "justificacion": "incertidumbre de accion",
                               "prioridad": 1.0 / (1 + e["visitas"]),
                               "criterio": "transicion observada",
                               "estado": "pendiente"})
        if not nuevos and len(self.descubrimientos) < 50:
            nuevos.append({"objetivo": "verificar transicion conocida",
                           "justificacion": "reducir incertidumbre de transicion",
                           "prioridad": 0.2, "criterio": "confirmacion repetida",
                           "estado": "pendiente"})
        self.objetivos.extend(nuevos[:2])
        self.objetivos = self.objetivos[-30:]

    def _experimento(self, s, a, s2, r, terminado):
        hipotesis = {"estado": str(s), "accion": a,
                     "prediccion": "transicion desconocida",
                     "observado": {"siguiente": str(s2), "recompensa": r,
                                   "terminal": terminado},
                     "conclusion": "observada_una_vez; pendiente_de_replicacion"}
        self.hipotesis.append(hipotesis)
        self.hipotesis = self.hipotesis[-200:]
        if len(self.mapa.estados) and len(self.descubrimientos) < 100:
            self.descubrimientos.append({
                "tipo": "transicion", "desde": str(s), "accion": a,
                "hacia": str(s2), "recompensa": r})

    # ------------------------------------------------------------------ carrera
    def episodio(self, semilla, aprender=True, presupuesto_restante=None,
                 control_aleatorio=False):
        obs = self.habitat.iniciar(semilla)
        retorno, pasos = 0.0, 0
        pasos_desde_checkpoint = 0
        rng_control = random.Random(semilla)
        while True:
            if presupuesto_restante is not None and pasos >= presupuesto_restante:
                break
            vector = obs.valores["vector"]
            clave = discretizar(vector)
            if aprender:
                self._formular_objetivos(clave)
                a, _ = self._decidir(clave)
            elif control_aleatorio:
                a = rng_control.choice(ACCIONES)
            else:
                fila = self.q.get(str(clave), {})
                a = max(ACCIONES, key=lambda x: (fila.get(x, 0.0), x))
            legales = self.habitat.acciones_disponibles(obs)
            if not any(int(opcion["parametros"]["accion"]) == a
                       for opcion in legales):
                raise RuntimeError("El hábitat no ofrece la acción elegida.")
            solicitud = ActionRequest(
                id="{}:{}:{}".format(self.identidad, obs.contexto_id, pasos),
                observacion_id=obs.observacion_id,
                nombre="step",
                parametros={"accion": a},
            )
            recibo = self.habitat.actuar(solicitud)
            if not recibo.aceptada:
                raise RuntimeError("El hábitat rechazó la acción: %s" % recibo.detalle)
            consecuencia = self.habitat.consecuencia(recibo.action_id)
            if consecuencia.estado != "confirmada" or consecuencia.recompensa is None:
                raise RuntimeError("El hábitat no confirmó la consecuencia de la acción.")
            obs2 = consecuencia.observacion
            if obs2 is None:
                raise RuntimeError("La consecuencia no incluyó la observación siguiente.")
            r = consecuencia.recompensa
            terminado = consecuencia.terminal
            clave2 = discretizar(obs2.valores["vector"])
            if aprender:
                self._aprender(clave, a, r, clave2, terminado)
                self.mapa.registrar(clave, a, r, clave2, terminado)
                self._experimento(clave, a, clave2, r, terminado)
                self.estado["pasos"] += 1
                pasos_desde_checkpoint += 1
                if pasos_desde_checkpoint >= self.checkpoint_pasos:
                    self.estado["episodio_en_curso"] = {
                        "numero": self.estado["episodios"] + 1,
                        "pasos": pasos + 1,
                        "retorno": round(retorno + r, 3),
                    }
                    self._persistir_estado()
                    self._dashboard()
                    pasos_desde_checkpoint = 0
            retorno += r
            pasos += 1
            obs = obs2
            if terminado:
                break
        return {"retorno": retorno, "pasos": pasos}

    def correr(self, episodios=150, eval_semillas=10):
        inicio = time.time()
        self.estado["corriendo"] = True
        self.estado["fase"] = "aprendizaje"
        for _ in range(episodios):
            if os.path.exists(self._ruta("STOP")):
                break
            restante = self.presupuesto - int(self.estado.get("pasos", 0))
            if restante <= 0:
                break
            indice = int(self.estado.get("episodios_iniciados", 0))
            self.estado["episodios_iniciados"] = indice + 1
            self._persistir_estado()
            try:
                r = self.episodio(1 + indice, presupuesto_restante=restante)
            except KeyboardInterrupt:
                self.estado["corriendo"] = False
                self.estado["recurso_segundos"] = round(time.time() - inicio, 2)
                self.guardar()
                self.habitat.cerrar()
                raise
            except Exception as error:  # noqa: BLE001
                self.estado["errores"] += 1
                self.habitat.cerrar()
                self._conectar_habitat()
                continue
            if r["pasos"] <= 0:
                break
            self.estado["episodios"] += 1
            self.historial_retornos.append(r["retorno"])
            self.estado["historial_retornos"] = self.historial_retornos[-100:]
            self.guardar()
        if os.path.exists(self._ruta("STOP")):
            self.estado["corriendo"] = False
            self.estado["fase"] = "detenido"
            self.estado.pop("episodio_en_curso", None)
            self.estado["recurso_segundos"] = round(time.time() - inicio, 2)
            self.guardar()
            self.habitat.cerrar()
            return {"detenido": True, "pasos": self.estado["pasos"]}
        self.estado["fase"] = "evaluacion"
        self.estado["recurso_segundos"] = round(time.time() - inicio, 2)
        semillas = list(range(1_000_000, 1_000_000 + eval_semillas))
        aprendido, control = [], []
        for indice, semilla in enumerate(semillas, start=1):
            self.estado["evaluacion_progreso"] = {
                "actual": indice, "total": len(semillas), "semilla": semilla
            }
            self.guardar()
            aprendido.append(self.episodio(semilla, aprender=False)["retorno"])
            control.append(self.episodio(
                semilla, aprender=False, control_aleatorio=True)["retorno"])
        pares_evaluacion = [
            {"semilla": semilla, "retorno_aprendido": round(agente, 3),
             "retorno_control_aleatorio": round(base, 3),
             "diferencia": round(agente - base, 3)}
            for semilla, agente, base in zip(semillas, aprendido, control)
        ]
        cobertura = self.mapa.cobertura(6 * 4 * 5 * 4)
        resultado = {"identidad": self.identidad, "curiosidad": self.curiosidad,
                     "episodios": self.estado["episodios"],
                     "pasos": self.estado["pasos"],
                     "checkpoint_pasos": self.checkpoint_pasos,
                     "cobertura": cobertura,
                     "estados_mapa": len(self.mapa.estados),
                     "transiciones_descubiertas": len(self.descubrimientos),
                     "objetivos_formulados": len(self.objetivos),
                     "hipotesis": len(self.hipotesis),
                     "retorno_aprendido": round(statistics.mean(aprendido), 3),
                     "retorno_control_aleatorio": round(statistics.mean(control), 3),
                     "diferencia_vs_control": round(
                         statistics.mean(aprendido) - statistics.mean(control), 3
                     ),
                     "victorias_vs_control": sum(
                         item["diferencia"] > 0 for item in pares_evaluacion
                     ),
                     "empates_vs_control": sum(
                         item["diferencia"] == 0 for item in pares_evaluacion
                     ),
                     "derrotas_vs_control": sum(
                         item["diferencia"] < 0 for item in pares_evaluacion
                     ),
                     "evaluacion_por_semilla": pares_evaluacion,
                     "semillas_evaluacion": semillas,
                     "retorno_ultimos_20": round(statistics.mean(self.historial_retornos[-20:]), 3)
                     if self.historial_retornos else 0.0,
                     "errores": self.estado["errores"],
                     "segundos": self.estado["recurso_segundos"]}
        self.estado["rondas_evaluacion"] = int(self.estado.get("rondas_evaluacion", 0)) + 1
        with open(self._ruta("evaluaciones.jsonl"), "a", encoding="utf-8" ) as fh:
            registro = {"ronda": self.estado["rondas_evaluacion"], **resultado}
            fh.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.estado["corriendo"] = False
        self.estado["fase"] = "completado"
        self.estado.pop("episodio_en_curso", None)
        self.estado.pop("evaluacion_progreso", None)
        self.estado["recurso_segundos"] = round(time.time() - inicio, 2)
        self.estado["evaluacion"] = {
            "retorno_aprendido": resultado["retorno_aprendido"],
            "retorno_control_aleatorio": resultado["retorno_control_aleatorio"],
            "diferencia_vs_control": resultado["diferencia_vs_control"],
            "semillas": semillas,
        }
        with open(self._ruta("resultado.json"), "w", encoding="utf-8") as fh:
            json.dump(resultado, fh, indent=2, ensure_ascii=False)
        self.guardar()
        print(json.dumps(resultado, ensure_ascii=False, indent=2), flush=True)
        self.habitat.cerrar()
        return resultado

    def _dashboard(self):
        from .dashboard import render
        render(self._ruta("tablero.html"), {
            "conectado": "SIMULACIÓN · " + str(self.estado.get("fase", "activa")).upper(),
            "habitat": self.manifiesto.nombre,
            "identidad": self.identidad, "mision": MISION,
            "episodios": self.estado["episodios"], "pasos": self.estado["pasos"],
            "retorno": (self.estado.get("episodio_en_curso") or {}).get("retorno", self.historial_retornos[-1] if self.historial_retornos else 0),
            "mejor": max(self.historial_retornos) if self.historial_retornos else 0,
            "epsilon": 0.0, "estados_q": len(self.q),
            "acciones": {}, "errores": self.estado["errores"],
            "historial": self.historial_retornos[-20:],
            "cobertura": self.mapa.cobertura(6 * 4 * 5 * 4),
            "objetivos": self.objetivos[-3:], "hipotesis": self.hipotesis[-3:],
            "descubrimientos": len(self.descubrimientos),
            "evaluacion": self.estado.get("evaluacion"),
            "evaluacion_progreso": self.estado.get("evaluacion_progreso"),
            "episodio_en_curso": self.estado.get("episodio_en_curso"),
        }, self._eventos())

    def _eventos(self):
        return [{"episodio": self.estado["episodios"], "tipo": "exploracion",
                 "detalle": "estados=%d objetivos=%d" % (
                     len(self.mapa.estados), len(self.objetivos))}]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodios", type=int, default=150)
    parser.add_argument("--eval-semillas", type=int, default=10)
    parser.add_argument("--checkpoint-pasos", type=int, default=50)
    parser.add_argument("--salida", default=".runs/autonomo")
    parser.add_argument("--sin-curiosidad", action="store_true")
    parser.add_argument("--continuo", action="store_true", help="reanuda el aprendizaje tras cada evaluación")
    parser.add_argument("--servir", action="store_true",
                        help="mantiene una dashboard HTTP actualizada mientras explora")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--puerto", type=int, default=8890)
    args = parser.parse_args()
    organismo = ExploradorAutonomo(
        args.salida, curiosidad=not args.sin_curiosidad,
        checkpoint_pasos=args.checkpoint_pasos,
    )
    if args.servir:
        from .servicio import servir
        servir(organismo, args.episodios, args.eval_semillas, args.host, args.puerto, args.continuo)
    else:
        organismo.correr(args.episodios, args.eval_semillas)
