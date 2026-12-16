"""Regresión contable del motor de mercado simulado de MICELIO."""

import unittest

from micelio.operacion.mercado import CAPITAL, FEE, QTY, EsporaMercado


class MercadoContabilidadTests(unittest.TestCase):
    def crear_espora(self, posicion, entrada):
        espora = EsporaMercado(None, "test", "test", "BTCUSDT", 1)
        espora.posicion = posicion
        espora.entrada = entrada
        espora.comision_entrada = entrada * QTY * FEE
        espora.equity = CAPITAL - espora.comision_entrada
        espora._decidir = lambda clave: ("CLOSE", "test")
        return espora

    def test_cierre_long_acredita_pnl_y_ambas_comisiones(self):
        espora = self.crear_espora(1, 100.0)
        espora.paso(110.0, 110.1)

        bruto = (110.0 - 100.0) * QTY
        comision_entrada = 100.0 * QTY * FEE
        comision_salida = 110.0 * QTY * FEE
        esperado = CAPITAL + bruto - comision_entrada - comision_salida

        self.assertAlmostEqual(espora.equity, esperado)
        self.assertAlmostEqual(espora.realizado, bruto - comision_entrada - comision_salida)
        self.assertEqual(espora.posicion, 0)
        self.assertEqual(espora.entrada, 0.0)
        self.assertEqual(espora.comision_entrada, 0.0)

    def test_cierre_short_acredita_pnl_y_ambas_comisiones(self):
        espora = self.crear_espora(-1, 110.0)
        espora.paso(99.9, 100.0)

        bruto = (110.0 - 100.0) * QTY
        comision_entrada = 110.0 * QTY * FEE
        comision_salida = 100.0 * QTY * FEE
        esperado = CAPITAL + bruto - comision_entrada - comision_salida

        self.assertAlmostEqual(espora.equity, esperado)
        self.assertAlmostEqual(espora.realizado, bruto - comision_entrada - comision_salida)

    def test_realizado_no_se_suma_dos_veces_al_equity(self):
        espora = self.crear_espora(1, 100.0)
        espora.paso(110.0, 110.1)
        equity_tras_cierre = espora.equity
        espora.paso(110.0, 110.1)

        self.assertAlmostEqual(espora.equity, equity_tras_cierre)
        self.assertAlmostEqual(espora.valor(110.0, 110.1), equity_tras_cierre)


if __name__ == "__main__":
    unittest.main()
