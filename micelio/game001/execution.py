"""Execution model: action -> fill price, independent of the data source."""

from .providers import BarProvider, TickProvider, validate_ticks


class ExecutionModel:
    """Delegates fills to the provider and documents the side convention.

    Buys (OPEN_LONG, CLOSE_SHORT) fill at Ask; sells (OPEN_SHORT, CLOSE_LONG)
    fill at Bid when the provider exposes a spread. Bar fixtures have bid == ask.
    """

    @staticmethod
    def fill(provider, index: int, action: str, position_side: int = 0) -> float:
        return float(provider.execute(index, action, position_side))

    @staticmethod
    def terminal(provider, index: int, side: int) -> float:
        return float(provider.terminal_price(index, side))


__all__ = ["BarProvider", "TickProvider", "validate_ticks", "ExecutionModel"]
