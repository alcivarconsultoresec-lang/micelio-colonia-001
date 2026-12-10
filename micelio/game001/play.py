"""Manual CLI to experience GAME-001A without installing dependencies."""
from __future__ import annotations

from .environment import Game001


def render(observation):
    bars = observation["bars"]
    width = 52
    recent = bars[-width:]
    lows = [bar["low"] for bar in recent]
    highs = [bar["high"] for bar in recent]
    floor, ceiling = min(lows), max(highs)
    span = max(ceiling - floor, 1e-9)
    rows = [[" " for _ in recent] for _ in range(12)]
    for x, bar in enumerate(recent):
        y_hi = 11 - int((bar["high"] - floor) / span * 11)
        y_lo = 11 - int((bar["low"] - floor) / span * 11)
        y_open = 11 - int((bar["open"] - floor) / span * 11)
        y_close = 11 - int((bar["close"] - floor) / span * 11)
        for y in range(min(y_hi, y_lo), max(y_hi, y_lo) + 1):
            rows[y][x] = "│"
        rows[y_open][x] = "┤" if bar["close"] >= bar["open"] else "├"
        rows[y_close][x] = "█"
    print("\n".join("".join(row) for row in rows))
    print(f"Rango visible: {floor:.3f} — {ceiling:.3f}")


def main():
    game = Game001(seed=17, episode_length=120, window=32)
    observation = game.reset()
    print("MICELIO GAME-001A — mundo experimental (sin dinero real)")
    print("Acciones: w=esperar, l=abrir largo, s=abrir corto, c=cerrar, h=mantener, q=salir")
    while not game.done:
        render(observation)
        pos = observation["position"]
        print(
            f"barra={observation['bar_index']} saldo={observation['cash']:.2f} "
            f"patrimonio={observation['equity']:.2f} posición={pos}"
        )
        command = input("> ").strip().lower()
        if command == "q":
            break
        action = {
            "w": "WAIT", "h": "HOLD", "l": "OPEN_LONG",
            "s": "OPEN_SHORT", "c": "CLOSE"
        }.get(command)
        if action is None:
            print("Comando desconocido.")
            continue
        try:
            observation, reward, done, info = game.step(action)
            print(f"recompensa={reward:+.4f} info={info}")
        except ValueError as error:
            print(f"Acción no disponible: {error}")
    print("Episodio terminado.")
    print(f"Resultado neto realizado: {sum(t['net'] for t in game.closed_trades):+.4f}")
    print(f"Operaciones cerradas: {len(game.closed_trades)}")


if __name__ == "__main__":
    main()
