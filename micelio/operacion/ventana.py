"""Ventana nativa de MICELIO: operación en vivo con datos reales de Binance."""

import json
import tkinter as tk
import urllib.request
from tkinter import ttk

URL = "http://127.0.0.1:8899/estado"
FONDO = "#0b0f14"
PANEL = "#0d1117"
TEXTO = "#e6edf3"
AZUL = "#58a6ff"
VERDE = "#3fb950"
ROJO = "#f85149"
GRIS = "#8b949e"


class VentanaMicelio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MICELIO — OPERACIÓN EN VIVO")
        self.geometry("1180x760")
        self.configure(bg=FONDO)
        self.estado = None
        self._construir()
        self.after(500, self._refrescar)

    def _construir(self):
        cab = tk.Frame(self, bg=FONDO)
        cab.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(cab, text="MICELIO", bg=FONDO, fg=AZUL,
                 font=("Consolas", 26, "bold")).pack(side="left")
        tk.Label(cab, text="  observatorio de esporas en mercado real",
                 bg=FONDO, fg=GRIS, font=("Consolas", 11)).pack(side="left", pady=(12, 0))
        self.lbl_conexion = tk.Label(cab, text="conectando…", bg=FONDO, fg=GRIS,
                                     font=("Consolas", 10))
        self.lbl_conexion.pack(side="right", pady=(12, 0))

        self.marco_mercado = tk.Frame(self, bg=FONDO)
        self.marco_mercado.pack(fill="x", padx=18, pady=6)
        self.labels_mercado = {}

        self.marco_esporas = tk.Frame(self, bg=FONDO)
        self.marco_esporas.pack(fill="both", expand=False, padx=18, pady=8)
        self.paneles = {}

        marco_reg = tk.LabelFrame(self, text=" Actividad reciente ", bg=FONDO, fg=AZUL,
                                  font=("Consolas", 10, "bold"), bd=1, relief="solid")
        marco_reg.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self.registro = tk.Text(marco_reg, bg=PANEL, fg=TEXTO, font=("Consolas", 10),
                                height=10, bd=0, highlightthickness=0)
        self.registro.pack(fill="both", expand=True, padx=8, pady=8)
        self.registro.configure(state="disabled")

    def _panel_espora(self, padre, e):
        marco = tk.Frame(padre, bg=PANEL, bd=1, relief="solid")
        marco.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(marco, text="%s · %s" % (e["identidad"], e["rol"]),
                 bg=PANEL, fg=VERDE, font=("Consolas", 12, "bold")).pack(
            anchor="w", padx=12, pady=(10, 4))
        valores = {}
        for fila in ("símbolo", "ciclos", "posición", "P&L", "equity",
                     "última acción", "actualizaciones Q", "estados Q", "epsilon"):
            linea = tk.Frame(marco, bg=PANEL)
            linea.pack(fill="x", padx=12, pady=1)
            tk.Label(linea, text=fila, bg=PANEL, fg=GRIS,
                     font=("Consolas", 10)).pack(side="left")
            v = tk.Label(linea, text="—", bg=PANEL, fg=TEXTO,
                         font=("Consolas", 10, "bold"))
            v.pack(side="right")
            valores[fila] = v
        return {"marco": marco, "valores": valores}

    def _refrescar(self):
        try:
            with urllib.request.urlopen(URL, timeout=3) as r:
                self.estado = json.loads(r.read().decode())
            self._pintar()
        except Exception as error:  # noqa: BLE001
            self.lbl_conexion.configure(text="reintentando: %s" % error, fg=ROJO)
        self.after(1000, self._refrescar)

    def _pintar(self):
        d = self.estado
        self.lbl_conexion.configure(
            text="%s · act. %s" % (d["entorno"], d["actualizado"]), fg=VERDE)
        for simbolo, p in d["mercado"].items():
            if simbolo not in self.labels_mercado:
                card = tk.Frame(self.marco_mercado, bg=PANEL, bd=1, relief="solid")
                card.pack(side="left", fill="x", expand=True, padx=(0, 10))
                tk.Label(card, text=simbolo, bg=PANEL, fg=AZUL,
                         font=("Consolas", 14, "bold")).pack(anchor="w", padx=12, pady=(8, 2))
                bid = tk.Label(card, text="—", bg=PANEL, fg=TEXTO, font=("Consolas", 12))
                bid.pack(anchor="w", padx=12)
                ask = tk.Label(card, text="—", bg=PANEL, fg=TEXTO, font=("Consolas", 12))
                ask.pack(anchor="w", padx=12)
                marca = tk.Label(card, text="", bg=PANEL, fg=GRIS, font=("Consolas", 9))
                marca.pack(anchor="w", padx=12, pady=(0, 8))
                self.labels_mercado[simbolo] = (bid, ask, marca)
            bid, ask, marca = self.labels_mercado[simbolo]
            bid.configure(text="bid  %s" % p["bid"])
            ask.configure(text="ask  %s" % p["ask"])
            marca.configure(text="marca %s UTC" % d["marcas"].get(simbolo, ""))
        for e in d["esporas"]:
            if e["identidad"] not in self.paneles:
                self.paneles[e["identidad"]] = self._panel_espora(self.marco_esporas, e)
            v = self.paneles[e["identidad"]]["valores"]
            pnl = "%+.2f" % e["pnl"]
            color = VERDE if e["pnl"] >= 0 else ROJO
            datos = {"símbolo": e["simbolo"], "ciclos": str(e["ciclos"]),
                     "posición": e["posicion"], "P&L": pnl,
                     "equity": "%.2f" % e["equity"],
                     "última acción": e["ultima_accion"],
                     "actualizaciones Q": str(e["actualizaciones"]),
                     "estados Q": str(e["estados_q"]),
                     "epsilon": "%.3f" % e["epsilon"]}
            for clave, valor in datos.items():
                v[clave].configure(text=valor, fg=color if clave == "P&L" else TEXTO)
        self.registro.configure(state="normal")
        self.registro.delete("1.0", "end")
        for e in d["esporas"]:
            self.registro.insert("end", "%s [%s] %s · %s · pnl %+.2f · Q %d · eps %.3f\n" % (
                d["actualizado"][-9:], e["identidad"], e["rol"], e["ultima_accion"],
                e["pnl"], e["actualizaciones"], e["epsilon"]))
        self.registro.configure(state="disabled")


if __name__ == "__main__":
    VentanaMicelio().mainloop()
