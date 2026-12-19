"""Coletor explícito do MT5. Arquiva lotes mensais e atualiza uma visão por símbolo."""
import argparse
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd


def gravar(df, caminho):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=caminho.parent, delete=False, encoding="utf8", newline="") as f:
        df.to_csv(f, index=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, caminho)


def acumular(df, destino, simbolo):
    destino = Path(destino)
    pasta = destino.parent/"lotes"/destino.stem
    pasta.mkdir(exist_ok=True, parents=True)
    if destino.exists():
        anterior = pd.read_csv(destino, parse_dates=["datetime"])
        if "simbolo" not in anterior or set(anterior.simbolo) != {simbolo}:
            if "simbolo" in anterior:
                raise ValueError("Símbolo incompatível")
            import shutil
            legado = pasta/"legado_sem_origem.csv"
            if legado.exists():
                raise ValueError("Já existe uma cópia legada. Confira os arquivos.")
            shutil.copy2(destino, legado)
            print("Origem antiga não confirmada. Arquivo original preservado em", legado)
            anterior = df.iloc[:0]
        df = pd.concat([anterior, df], ignore_index=True)
    df = df.drop_duplicates("datetime", keep="last").sort_values("datetime")
    for mes, grupo in df.groupby(df.datetime.dt.strftime("%Y-%m")):
        import hashlib
        digest = hashlib.sha256(grupo.to_csv(index=False).encode()).hexdigest()
        arquivo = pasta/f"{mes}-{digest}.csv"
        if not arquivo.exists():
            gravar(grupo, arquivo)
    gravar(df, destino)
    print(destino, len(df), df.datetime.min(), df.datetime.max())


def exporta(mt, simbolo, dias, periodo):
    if not re.fullmatch(r"[A-Za-z0-9_$.-]+", simbolo) or not mt.symbol_select(simbolo, True):
        raise ValueError("Símbolo inválido ou indisponível")
    minutos = 1 if periodo == "M1" else 5
    fim = pd.Timestamp.now(tz="UTC").floor(f"{minutos}min")-pd.Timedelta(seconds=1)
    ini = fim - timedelta(days=dias)
    rates = mt.copy_rates_range(simbolo, getattr(mt,"TIMEFRAME_"+periodo),
                                ini.to_pydatetime(), fim.to_pydatetime())
    if rates is None or not len(rates):
        raise RuntimeError(f"Sem barras para {simbolo}: {mt.last_error()}")
    df = pd.DataFrame(rates)
    df["utc"] = pd.to_datetime(df.pop("time"), unit="s", utc=True)
    df["datetime"] = df.utc.dt.tz_convert("America/Sao_Paulo").dt.tz_localize(None)
    df["simbolo"] = simbolo
    df["volume"] = df.tick_volume
    df = df.set_index("datetime").between_time("09:00","18:20").reset_index()
    if df.empty or df.datetime.duplicated().any():
        raise ValueError("Série vazia ou timestamps duplicados")
    destino = Path("dados")/(f"{simbolo.lower()}_1min.csv" if periodo=="M1" else f"acoes/{simbolo}.csv")
    acumular(df, destino, simbolo)
    if df.utc.min() > ini + timedelta(days=5) or df.utc.max() < fim - timedelta(days=5):
        raise RuntimeError("Cobertura parcial arquivada. Confira limite de barras e vencimento.")


if __name__ == "__main__":
    import MetaTrader5 as mt
    p = argparse.ArgumentParser()
    p.add_argument("--simbolo", nargs="+", default=["WIN$", "WDO$"])
    p.add_argument("--dias", type=int, default=180)
    p.add_argument("--periodo", choices=["M1","M5"], default="M1")
    a = p.parse_args()
    if a.dias <= 0 or not mt.initialize():
        raise SystemExit("Verifique dias e o terminal")
    try:
        for simbolo in a.simbolo:
            exporta(mt, simbolo, a.dias, a.periodo)
    finally:
        mt.shutdown()
