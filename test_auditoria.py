import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import sqlite3
import pandas as pd

import executor_mt5 as e
from comparar_acoes import sessoes, operacao
from exportar_dados import acumular
from robo.backtest import backtest_orb, Resultado, Trade
from robo.contratos import WIN
from robo.estrategia import DEFAULTS
from robo.risco import GestorRisco, ParametrosRisco
from robo.metricas import calcula_metricas
from robo.reserva import proteger
from robo.estrategia_sentinela import dias_validos


class TestAuditoria(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026,11,10,10,tzinfo=e.BR)
        self.mt = m = Mock(ACCOUNT_TRADE_MODE_DEMO=0, DEAL_ENTRY_IN=0, DEAL_ENTRY_INOUT=2,
                           DEAL_TYPE_BUY=0, SYMBOL_TRADE_MODE_FULL=4, TRADE_RETCODE_DONE=1)
        m.account_info.return_value = NS(login=10,server="demo",trade_mode=0,equity=10000)
        m.history_deals_get.return_value = m.positions_get.return_value = m.orders_get.return_value = ()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.s = e.Sessao(m,"WIN","WINZ26",True,self.db,self.t)

    def test_real(self):
        self.mt.account_info.return_value.trade_mode=2
        with self.assertRaises(RuntimeError):
            self.s.enviar({"symbol":"WINZ26"})
        self.mt.order_send.assert_not_called()

    def test_falha(self):
        for campo in ("positions_get","orders_get","history_deals_get"):
            f=getattr(self.mt,campo)
            f.return_value=None
            with self.assertRaises(RuntimeError):
                self.s.passo(self.t)
            f.return_value=()
        self.mt.order_send.assert_not_called()

    def test_rejeicao(self):
        self.mt.order_send.return_value=NS(retcode=7)
        with self.assertRaises(RuntimeError):
            self.s.enviar({"symbol":"WINZ26"})

    def test_reinicio(self):
        self.assertTrue(e.reservar(self.db,self.s.chave+"compra"))
        self.mt.account_info.return_value.equity=9000
        nova=e.Sessao(self.mt,"WIN","WINZ26",True,self.db,self.t)
        self.assertEqual(nova.capital,10000)
        self.assertFalse(e.reservar(self.db,nova.chave+"compra"))

    def test_preenchimentos(self):
        d=NS(magic=e.MAGIC,symbol="WINZ26",entry=0,type=0,order=1,profit=-5,fee=0,commission=0,swap=0)
        outro=NS(**{**vars(d),"order":2,"symbol":"WDOZ26"})
        self.mt.history_deals_get.return_value=[d,d,outro]
        self.assertEqual(e.historico(self.mt,self.t,"WINZ26")[:2],(-15,{1:"compra"}))

    def test_ultimo_segundo(self):
        inicio=self.t.replace(hour=9)
        self.mt.copy_rates_range.return_value=[dict(time=(inicio+timedelta(minutes=i)).timestamp(), high=100+i,low=90) for i in range(15)]
        self.assertEqual(e.abertura(self.mt,"WINZ26",self.t,DEFAULTS["WIN"]),(114,90))
        self.assertEqual(self.mt.copy_rates_range.call_args.args[-1].minute,14)

    def test_cancelamento_incerto(self):
        self.mt.orders_get.return_value=[NS(magic=e.MAGIC,ticket=1)]
        self.mt.order_send.return_value=NS(retcode=1)
        with self.assertRaises(RuntimeError):
            self.s.passo(self.t.replace(hour=18))

    def test_dias(self):
        idx=pd.date_range("2026-07-01 09:00",periods=400,freq="min")
        d=pd.DataFrame({"datetime":idx})
        self.assertTrue(dias_validos(d.set_index("datetime"),400)[0].empty)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"neutro.csv"
            d.to_csv(f,index=False)
            with self.assertRaises(SystemExit):
                proteger(f)

    def test_parcial(self):
        r=Resultado(capital_inicial=100, capital_final=101)
        r.trades=[Trade(self.t,"compra",1,1,1,1,1,0,x,"stop",self.t.time(),self.t.time()) for x in [3,-2]]
        self.assertEqual(calcula_metricas(r)["trades"],1)
        self.assertEqual(calcula_metricas(r)["drawdown_maximo_rs"],-2)

    def test_acumular(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"dados.csv"
            for i in (0,1,1):
                acumular(pd.DataFrame({"datetime":[self.t.replace(tzinfo=None)+timedelta(minutes=i)],
                                       "simbolo":["PETR4"]}),f,"PETR4")
            self.assertEqual(len(pd.read_csv(f)),2)

    def test_orb(self):
        idx=pd.date_range("2026-03-02 09:00",periods=511,freq="min")
        df=pd.DataFrame(dict(open=100000,high=100100,low=99900,close=100000),index=idx)
        df.iloc[15:,1:3]=[100600,100000]
        r=backtest_orb(df,WIN,DEFAULTS["WIN"],GestorRisco(10000,ParametrosRisco(),WIN))
        self.assertEqual([t.lado for t in r.trades],["compra"])

    def test_acao(self):
        idx=pd.date_range("2026-03-02 10:10",periods=77,freq="5min")
        g=pd.DataFrame(dict(open=40,high=40,low=40,close=40,volume=100),index=idx)
        self.assertFalse(sessoes(g.iloc[:-1]))
        g.iloc[6:,:4]=41
        g.iloc[7,1:3]=[42,40]
        op=operacao(g,100,10000,.00023,0,1)
        self.assertEqual((op["inicio"],op["motivo"],op["qtd"]),(idx[7],"stop",200))
