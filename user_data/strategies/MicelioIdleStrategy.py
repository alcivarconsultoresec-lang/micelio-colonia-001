from pandas import DataFrame
from freqtrade.strategy import IStrategy


class MicelioIdleStrategy(IStrategy):
    """Estrategia pasiva: no genera señales propias.

    Las únicas entradas/salidas proceden de decisiones explícitas de MICELIO
    por la API REST. Evita que el motor opere por su cuenta.
    """
    INTERFACE_VERSION = 3
    can_short = False
    timeframe = "5m"
    startup_candle_count = 1
    minimal_roi = {"0": 100}
    stoploss = -0.10
    process_only_new_candles = True
    use_exit_signal = False
    position_adjustment_enable = False

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["enter_long"] = 0
        dataframe["enter_tag"] = None
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["exit_long"] = 0
        dataframe["exit_tag"] = None
        return dataframe
