"""Laboratório M5 em reais. Uma carteira independente por ativo, sem ordens."""
import argparse
from pathlib import Path
import math
import pandas as pd
import numpy as np
from robo.dados import carrega_csv

LOTES = {"PETR4": 100, "VALE3": 100, "ITUB4": 100, "BOVA11": 1}


def sessoes(df):
    dados = {}
    for dia, g in df.groupby(df.index.normalize()):
        janela = g.between_time("10:10", "16:30")
        idx = pd.date_range(dia + pd.Timedelta("10:10:00"), periods=77, freq="5min")
        if janela.index.equals(idx) and (janela.volume > 0).all():
            dados[dia] = janela
    return dados


def operacao(g, lote, capital, taxa, corretagem, ticks):
    # Preços em centavos. Uma entrada comprada até 15h, sem alavancagem.
    p = (g[["open", "high", "low", "close"]] * 100).round().astype(int)
    teto = p.high.iloc[:6].max()
    sinais = p.iloc[6:].between_time("10:40", "14:55")
    rompimento = sinais[sinais.close > teto]
    if rompimento.empty:
        return
    inicio = rompimento.index[0] + pd.Timedelta(minutes=5)
    caminho = p.loc[inicio:]
    entrada = int(caminho.open.iloc[0]) + ticks
    distancia = math.ceil(entrada * .005)
    stop, alvo = entrada - distancia, entrada + 2 * distancia
    por_unidade = (distancia + ticks + taxa * (entrada + stop - ticks)) / 100
    quantidade = lote * math.floor(min((capital * .01 - 2*corretagem) / por_unidade,
                                       (capital - corretagem)*100/(entrada*(1+taxa))) / lote)
    if quantidade < lote:
        return
    for t, o, h, l, c in caminho.itertuples():
        if t == p.index[-1]:
            saida, motivo = o - ticks, "horario"
        elif l <= stop:
            saida, motivo = min(o, stop) - ticks, "stop"
        elif h > alvo:
            saida, motivo = alvo, "alvo"
        else:
            continue
        custo = quantidade*(entrada+saida)/100*taxa + 2*corretagem
        return dict(inicio=inicio, barra_saida=t, qtd=quantidade, entrada=entrada/100,
                    saida=saida/100, motivo=motivo, custos=round(custo, 2),
                    pnl=round(quantidade*(saida-entrada)/100-custo, 2))


def avaliar(series, capital=10000., taxa=.00023, corretagem=0., ticks=1):
    if not all(math.isfinite(v) and v >= 0 for v in [capital,taxa,corretagem,ticks]) or capital == 0:
        raise ValueError("Parâmetros inválidos")
    dias = sorted(set.intersection(*(set(s) for s in series.values())))
    if not dias:
        raise ValueError("Nenhum pregão completo em comum")
    resumo, diario = [], []
    for ativo, dados in series.items():
        saldo = capital
        resultados = []
        for dia in dias:
            op = operacao(dados[dia], LOTES[ativo], saldo, taxa, corretagem, ticks)
            diario.append(dict(ativo=ativo, data=dia.date(), **(op or {"pnl":0})))
            if op:
                saldo += op["pnl"]
                resultados.append(op["pnl"])
        v = pd.Series(resultados, dtype=float)
        curva = v.cumsum()
        perdas = -v[v<0].sum()
        resumo.append(dict(ativo=ativo, de=dias[0].date(), ate=dias[-1].date(), dias=len(dias),
                           trades=len(v), positivos=int((v>0).sum()), acerto=100*(v>0).mean(),
                           resultado=v.sum(), retorno_pct=100*v.sum()/capital,
                           queda_max=(curva.cummax().clip(lower=0)-curva).max() if len(v) else 0.,
                           fator=v[v>0].sum()/perdas if perdas else None))
    return pd.DataFrame(resumo).round(2), pd.DataFrame(diario)


def sensibilidade(diario):
    """Reamostragem pareada de blocos de 5 sessões, incluindo dias sem sinal."""
    matriz = diario.pivot(index="data", columns="ativo", values="pnl").sort_index()
    n = len(matriz)
    if n < 10:
        return pd.DataFrame()
    rng = np.random.default_rng(42)
    inicios = rng.integers(0, n, size=(10000, math.ceil(n/5), 1))
    indices = ((inicios + np.arange(5)) % n).reshape(10000, -1)[:, :n]
    valores = matriz.to_numpy()[indices].sum(axis=1)
    tabela = pd.DataFrame(np.percentile(valores, [2.5, 50, 97.5], axis=0).T,
                          index=matriz.columns, columns=["p025","mediana","p975"])
    if "BOVA11" in matriz:
        delta = valores - valores[:, [matriz.columns.get_loc("BOVA11")]]
        tabela[["dif_p025","dif_p975"]] = np.percentile(delta, [2.5,97.5],axis=0).T
    return tabela.round(2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pasta", type=Path, help="CSVs M5, um arquivo por ticker")
    p.add_argument("--ativos", nargs="+", choices=LOTES, default=list(LOTES))
    p.add_argument("--capital", type=float, default=10000.)
    p.add_argument("--taxa", type=float, default=.00023)
    p.add_argument("--corretagem", type=float, default=0., help="R$ por ordem")
    p.add_argument("--ticks", type=int, default=1)
    p.add_argument("--saida", type=Path, default=Path("resultados/acoes"))
    a = p.parse_args()
    dados = {s: sessoes(carrega_csv(a.pasta/f"{s}.csv")) for s in a.ativos}
    quadro, trades = avaliar(dados, a.capital, a.taxa, a.corretagem, a.ticks)
    print(quadro.to_string(index=False))
    a.saida.mkdir(parents=True, exist_ok=True)
    quadro.to_csv(a.saida/"resumo.csv", index=False)
    trades.to_csv(a.saida/"diario.csv", index=False)
    sensibilidade(trades).to_csv(a.saida/"sensibilidade.csv")
