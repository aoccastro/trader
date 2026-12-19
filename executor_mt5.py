"""ORB somente em DEMO. Observação por padrão. Nunca opera ações."""
import argparse
from datetime import datetime, timedelta, timezone
import logging
import math
from pathlib import Path
import re
import sqlite3
import time
from zoneinfo import ZoneInfo

import pandas as pd
from robo.contratos import CONTRATOS
from robo.estrategia import DEFAULTS, faixa, permite
from robo.risco import GestorRisco, ParametrosRisco

MAGIC = 20260812
BR = ZoneInfo("America/Sao_Paulo")
UTC = timezone.utc
log = logging.getLogger("demo")


def exigir(ok, mensagem):
    if not ok:
        raise RuntimeError(mensagem)


def conta(mt, anterior=None):
    info = mt.account_info()
    exigir(info is not None and info.trade_mode == mt.ACCOUNT_TRADE_MODE_DEMO, "Exige conta DEMO")
    chave = (info.login, info.server)
    exigir(anterior is None or chave == anterior, "Conta mudou")
    return chave


def contrato(mt, ativo, nome, agora):
    exigir(re.fullmatch(ativo + r"[FGHJKMNQUVXZ][0-9]{2}", nome), "Indique contrato explícito")
    s = mt.symbol_info(nome)
    exigir(s and s.name == nome and s.trade_mode == mt.SYMBOL_TRADE_MODE_FULL
           and s.start_time <= agora.timestamp() < s.expiration_time
           and math.isclose(s.trade_tick_size, CONTRATOS[ativo].tick), "Contrato inválido ou vencido")
    return s


def consultar(registros):
    exigir(registros is not None, "Estado MT5 desconhecido. Novas entradas bloqueadas")
    return [r for r in registros if r.magic == MAGIC]


def historico(mt, agora, nome):
    inicio = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    deals = consultar(mt.history_deals_get(inicio.astimezone(UTC), agora.astimezone(UTC)))
    pos = consultar(mt.positions_get())
    pnl = sum(d.profit+d.commission+d.fee+d.swap for d in deals) + sum(p.profit for p in pos)
    exigir(math.isfinite(pnl), "Resultado inválido")
    entradas = {d.order: ("compra" if d.type == mt.DEAL_TYPE_BUY else "venda")
                for d in deals if d.symbol == nome and d.entry in (mt.DEAL_ENTRY_IN, mt.DEAL_ENTRY_INOUT)}
    return pnl, entradas, pos


def abertura(mt, nome, agora, params):
    ini = agora.replace(hour=9, minute=0, second=0, microsecond=0)
    fim = ini + timedelta(minutes=params.minutos_range)
    exigir(agora >= fim, "Abertura em formação")
    raw = mt.copy_rates_range(nome, mt.TIMEFRAME_M1, ini.astimezone(UTC),
                              (fim-timedelta(seconds=1)).astimezone(UTC))
    exigir(raw is not None and len(raw) == params.minutos_range, "Faixa incompleta")
    df = pd.DataFrame(raw)
    df.index = pd.to_datetime(df.time, unit="s", utc=True).dt.tz_convert(BR).dt.tz_localize(None)
    exigir(faixa(df, params) and df.index[0] == ini.replace(tzinfo=None)
           and (df.high >= df.low).all() and (df.low > 0).all(), "Confira o fuso e as barras")
    return float(df.high.max()), float(df.low.min())


def reservar(db, chave):
    with db:
        return db.execute("INSERT OR IGNORE INTO eventos VALUES (?,?)", (chave, 1)).rowcount == 1


class Sessao:
    def __init__(self, mt, ativo, nome, demo, db, agora):
        self.mt, self.ativo, self.nome, self.demo, self.db = mt, ativo, nome, demo, db
        self.identidade = conta(mt)
        self.dia = agora.date()
        self.c, self.p = CONTRATOS[ativo], DEFAULTS[ativo]
        self.cfg = ParametrosRisco()
        self.prefixo = repr((self.identidade, self.dia, demo))
        self.chave = self.prefixo + nome
        db.execute("CREATE TABLE IF NOT EXISTS eventos(id TEXT PRIMARY KEY, valor REAL NOT NULL)")
        pnl, _, _ = historico(mt, agora, nome)
        info = mt.account_info()
        exigir(info is not None and math.isfinite(info.equity), "Saldo indisponível")
        conta(mt, self.identidade)
        with db:
            db.execute("INSERT OR IGNORE INTO eventos VALUES (?,?)", (self.prefixo, info.equity-pnl))
        self.capital = self.valor(self.prefixo)
        exigir(self.capital > 0, "Capital inválido")

    def valor(self, chave):
        r = self.db.execute("SELECT valor FROM eventos WHERE id=?", (chave,)).fetchone()
        return r[0] if r else None

    def enviar(self, req):
        exigir(self.demo and req["symbol"] == self.nome, "Envio bloqueado")
        conta(self.mt, self.identidade)
        r = self.mt.order_send(req)
        exigir(r is not None and r.retcode == self.mt.TRADE_RETCODE_DONE,
               f"Resposta incerta, rejeitada ou parcial: {getattr(r,'retcode',None)}. Reconciliar")
        return r

    def cotacao(self, agora):
        t = self.mt.symbol_info_tick(self.nome)
        exigir(t and 0 < t.bid <= t.ask and 0 <= agora.timestamp()-t.time <= 30, "Cotação inválida")
        return t

    def mercado(self, compra, volume, preco, **extras):
        mt = self.mt
        s = contrato(mt, self.ativo, self.nome, datetime.now(BR))
        exigir(s.filling_mode & 3, "Sem FOK ou IOC")
        return self.enviar(dict(action=mt.TRADE_ACTION_DEAL, symbol=self.nome, volume=float(volume),
                                type=mt.ORDER_TYPE_BUY if compra else mt.ORDER_TYPE_SELL,
                                price=preco, magic=MAGIC, deviation=5,
                                type_filling=mt.ORDER_FILLING_FOK if s.filling_mode & 1 else mt.ORDER_FILLING_IOC,
                                **extras))

    def passo(self, agora):
        mt, nome, p, c = self.mt, self.nome, self.p, self.c
        conta(mt, self.identidade)
        pnl, entradas, todas = historico(mt, agora, nome)
        pos = [v for v in todas if v.symbol == nome]
        pendentes = consultar(mt.orders_get(symbol=nome))
        if pnl <= -self.capital*self.cfg.perda_maxima_dia_pct/100:
            reservar(self.db, self.prefixo+"bloqueio")
        fim = agora.date() != self.dia or agora.time() >= p.hora_zeragem
        bloqueio = self.valor(self.prefixo+"bloqueio")
        # Não arma ordens opostas. Remove pendências legadas antes de avaliar.
        if self.demo:
            for o in pendentes:
                self.enviar(dict(action=mt.TRADE_ACTION_REMOVE, symbol=nome, order=o.ticket))
            exigir(not consultar(mt.orders_get(symbol=nome)), "Cancelamento não confirmado")
        if fim or bloqueio:
            if self.demo:
                for v in pos:
                    t = self.cotacao(agora)
                    compra = v.type == mt.POSITION_TYPE_SELL
                    self.mercado(compra, v.volume, t.ask if compra else t.bid, position=v.ticket)
                exigir(not consultar(mt.positions_get(symbol=nome)), "Zeragem não confirmada")
            return True
        if pos or pendentes or len(entradas) >= p.max_trades_dia:
            return False
        ini = agora.replace(hour=9, minute=0, second=0, microsecond=0)
        if agora < ini+timedelta(minutes=p.minutos_range) or agora.time() > p.hora_limite_entrada:
            return False
        contrato(mt, self.ativo, nome, agora)
        h, l = abertura(mt, nome, agora, p)
        if h-l > p.range_maximo:
            return False
        t = self.cotacao(agora)
        if t.last <= 0 or not math.isfinite(t.last):
            return False
        if t.last >= h+p.ticks_confirmacao*c.tick:
            lado, preco, sinal, extremo = "compra", t.ask, 1, l
        elif t.last <= l-p.ticks_confirmacao*c.tick:
            lado, preco, sinal, extremo = "venda", t.bid, -1, h
        else:
            return False
        usados = set(entradas.values())
        usados.update(k for k in ("compra","venda") if self.valor(self.chave+k))
        if not permite(lado, usados, p):
            return False
        dist = min(p.stop_maximo, (preco-extremo)*sinal)
        n = GestorRisco(self.capital+pnl, self.cfg, c).dimensiona(dist)
        if not n:
            return False
        exigir(not consultar(mt.positions_get(symbol=nome)), "Posição em aberto")
        # Prevenir interferência com posições manuais em contas de compensação.
        livres = mt.positions_get(symbol=nome)
        ordens = mt.orders_get(symbol=nome)
        exigir(livres is not None and not livres and ordens is not None and not ordens, "Símbolo ocupado")
        if not reservar(self.db, self.chave+lado):
            return False
        log.info("%s %s %s x %d", "DEMO" if self.demo else "OBS", nome, lado, n)
        if self.demo:
            # Um envio incerto deixa a intenção gravada. Não repetir às cegas.
            self.mercado(sinal==1, n, preco, sl=c.arredonda_tick(preco-sinal*dist),
                         tp=c.arredonda_tick(preco+sinal*dist*p.r_alvo))
            atual = consultar(mt.positions_get(symbol=nome))
            exigir(len(atual)==1 and atual[0].volume==n and atual[0].sl and atual[0].tp,
                   "Entrada não reconciliada")
        return False


if __name__ == "__main__":
    import MetaTrader5 as mt
    parser = argparse.ArgumentParser()
    parser.add_argument("--ativo", required=True, choices=CONTRATOS)
    parser.add_argument("--simbolo", required=True)
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--demo", action="store_true")
    modo.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(),
                        logging.FileHandler("executor_mt5.log", encoding="utf-8")])
    pasta = Path(__file__).resolve().parent/".estado"
    pasta.mkdir(exist_ok=True)
    exigir(mt.initialize(), "Falha ao iniciar MT5")
    try:
        conta(mt)
        exigir(mt.symbol_select(args.simbolo, True), "Símbolo indisponível")
        contrato(mt, args.ativo, args.simbolo, datetime.now(BR))
        with sqlite3.connect(pasta/"demo.sqlite") as db:
            sessao = Sessao(mt, args.ativo, args.simbolo, args.demo, db, datetime.now(BR))
            while not sessao.passo(datetime.now(BR)):
                time.sleep(1)
    except Exception:
        log.exception("BLOQUEADO. Verifique imediatamente posições e ordens no terminal DEMO.")
        raise
    finally:
        mt.shutdown()
