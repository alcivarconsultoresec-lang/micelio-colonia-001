"""Órganos de MICELIO: funciones colectivas ejecutables (v4.2).

Diferencia con la v1: allí un "órgano" era una etiqueta que agrupaba esporas y
aparecía siempre vacío. Aquí un órgano es una función que:

1. exige una **masa crítica** de esporas vivas de determinadas castas;
2. si no la tiene, queda en estado ``missing_tissue`` y **no ejecuta** nada;
3. si la tiene, **computa un resultado** a partir de los genomas de sus miembros,
   de modo que la composición de la colonia cambia lo que el órgano produce.

Los tres órganos son mecanismos reales del ciclo, no decoración:

* ``organo_planificador`` — ordena trabajo según coste/valor con la exploración
  media de sus miembros (arquitectas y analistas).
* ``organo_homeostasis`` — ajusta el presupuesto de mutación y el cupo de hijos
  según recursos y presión de selección (estabilizadoras y exploradoras).
* ``organo_memoria`` — consolida experiencias en lecciones reutilizables y fija
  el umbral de aceptación para las siguientes generaciones (analistas y colonizadoras).
"""

CASTAS = ("exploradora", "estabilizadora", "analista", "arquitecta", "colonizadora")


def _media(spores, key, default):
    valores = []
    for spore in spores:
        estrategia = (spore.get("genome") or {}).get("estrategia") or {}
        try:
            valores.append(float(estrategia.get(key, default)))
        except (TypeError, ValueError):
            continue
    return sum(valores) / len(valores) if valores else default


def _clamp(valor, bajo, alto):
    return max(bajo, min(alto, valor))


class Organo:
    nombre = "organo"
    proposito = ""
    castas = ()
    minimo = 1

    def miembros(self, spores):
        miembros = []
        for spore in spores:
            rol = spore.get("role") or spore.get("rol_evolutivo")
            if rol in self.castas and (spore.get("status") in ("elite", "survivor", "active", None)):
                miembros.append(spore)
        return miembros

    def estado(self, spores):
        miembros = self.miembros(spores)
        if len(miembros) < self.minimo:
            return {
                "organo": self.nombre,
                "estado": "missing_tissue",
                "proposito": self.proposito,
                "miembros": len(miembros),
                "necesarios": self.minimo,
                "castas": list(self.castas),
            }
        return {
            "organo": self.nombre,
            "estado": "operativo",
            "proposito": self.proposito,
            "miembros": len(miembros),
            "necesarios": self.minimo,
            "castas": list(self.castas),
        }

    def ejecutar(self, spores, contexto=None):
        estado = self.estado(spores)
        if estado["estado"] != "operativo":
            estado["resultado"] = None
            return estado
        estado["resultado"] = self.computar(self.miembros(spores), contexto or {})
        return estado

    def computar(self, miembros, contexto):  # pragma: no cover - contrato
        raise NotImplementedError


class OrganoPlanificador(Organo):
    nombre = "organo_planificador"
    proposito = "ordenar el trabajo por coste/valor usando la exploración del tejido"
    castas = ("arquitecta", "analista")
    minimo = 3

    def computar(self, miembros, contexto):
        tareas = list(contexto.get("tareas") or [])
        exploracion = _media(miembros, "exploracion", 0.3)
        temperatura = _media(miembros, "temperatura", 0.6)
        # Más exploración => se tolera más ruido al ordenar y se cubre más cola.
        tolerancia = 0.05 + 0.35 * exploracion
        ordenadas = []
        for index, tarea in enumerate(tareas):
            coste = max(1e-6, float(tarea.get("coste", 1)))
            valor = float(tarea.get("valor", 0))
            ruido = ((index * 37) % 100) / 100.0 - 0.5
            puntuacion = (valor / coste) * (1.0 + tolerancia * ruido * (1.0 - temperatura))
            ordenadas.append((puntuacion, index))
        ordenadas.sort(reverse=True)
        plan = [tareas[index] for _, index in ordenadas]
        return {
            "plan": plan,
            "tareas": len(plan),
            "exploracion_media": round(exploracion, 3),
            "tolerancia": round(tolerancia, 3),
        }


class OrganoHomeostasis(Organo):
    nombre = "organo_homeostasis"
    proposito = "regular presupuesto de mutación y cupo de hijos según recursos"
    castas = ("estabilizadora", "exploradora")
    minimo = 2

    def computar(self, miembros, contexto):
        recursos = float(contexto.get("recursos", 100.0))
        presion = float(contexto.get("presion", 0.1))
        mutacion = _media(miembros, "tasa_mutacion", 0.1)
        # Regla de control: si sobran recursos se explora; si faltan, se estabiliza.
        excedente = _clamp((recursos - 50.0) / 150.0, -0.5, 0.5)
        mutacion_objetivo = _clamp(mutacion + 0.10 * excedente - 0.20 * presion, 0.02, 0.45)
        cupo = 3 if recursos > 80 else 2
        return {
            "mutacion_sugerida": round(mutacion_objetivo, 3),
            "cupo_hijos": cupo,
            "excedente": round(excedente, 3),
            "presion": round(presion, 3),
            "accion": "explorar" if excedente > 0 else "estabilizar",
        }


class OrganoMemoria(Organo):
    nombre = "organo_memoria"
    proposito = "consolidar experiencias en lecciones y fijar el umbral de aceptación"
    castas = ("analista", "colonizadora")
    minimo = 2

    def computar(self, miembros, contexto):
        experiencias = list(contexto.get("experiencias") or [])
        ordenadas = sorted(experiencias, key=lambda e: float(e.get("score", 0.0)), reverse=True)
        lecciones = [
            {
                "generacion": item.get("generacion"),
                "score": round(float(item.get("score", 0.0)), 4),
                "regla": item.get("regla") or "conservar parametros de la generacion ganadora",
            }
            for item in ordenadas[:3]
        ]
        if ordenadas:
            mejores = [float(item.get("score", 0.0)) for item in ordenadas[:3]]
            umbral = round(sum(mejores) / len(mejores) * 0.98, 4)
        else:
            umbral = 0.0
        return {
            "lecciones": lecciones,
            "umbral_aceptacion": umbral,
            "experiencias": len(experiencias),
        }


ORGANOS = (OrganoPlanificador(), OrganoHomeostasis(), OrganoMemoria())


def evaluar_organos(spores, contexto=None):
    """Ejecuta todos los órganos y devuelve estado + resultados."""
    contexto = contexto or {}
    informe = [organo.ejecutar(spores, contexto) for organo in ORGANOS]
    operativos = [item for item in informe if item["estado"] == "operativo"]
    return {
        "organos": informe,
        "operativos": len(operativos),
        "total": len(informe),
        "cobertura": round(len(operativos) / float(len(informe)), 3),
        "resultados": {item["organo"]: item.get("resultado") for item in operativos},
    }
