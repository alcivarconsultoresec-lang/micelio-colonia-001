"""CLI de diagnóstico sanitizado. No imprime credenciales ni ejecuta órdenes."""

import argparse
import json

from .adaptador import AdaptadorMT5, ErrorMT5
from .mock import ProveedorMock


def diagnostico(mock=False, ruta_terminal=None, deps=None):
    if mock:
        p = ProveedorMock()
        return {"modo": "MOCK", "terminal": p.terminal().__dict__,
                "cuenta": p.cuenta().__dict__,
                "simbolos": [s.nombre for s in p.simbolos()],
                "tick": p.tick("EURUSD").__dict__, "solo_lectura": True}
    adaptador = AdaptadorMT5(ruta_terminal=ruta_terminal, deps=deps)
    try:
        adaptador.conectar()
        return {"modo": "MT5", "conectado": True,
                "estado": adaptador.estado_sanitizado(), "solo_lectura": True}
    except ErrorMT5 as error:
        return {"modo": "MT5", "conectado": False, "motivo": str(error),
                "solo_lectura": True,
                "instrucciones": "arrancar terminal MT5, misma sesión de usuario, "
                                 "Python 64-bit, pip install MetaTrader5"}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--ruta-terminal", default=None)
    parser.add_argument("--deps", default=None)
    args = parser.parse_args(argv)
    resultado = diagnostico(args.mock, args.ruta_terminal, args.deps)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if args.mock or resultado.get("conectado") else 1


if __name__ == "__main__":
    raise SystemExit(main())
