"""Limites de pesquisa do WIN. Registro local, compartilhado pelos CLIs."""
import hashlib
from pathlib import Path
import pandas as pd


def proteger(arquivo, liberar=False, bloco=False):
    if "holdout" in str(arquivo).lower() and not liberar:
        raise SystemExit("Holdout reservado")
    datas = pd.read_csv(arquivo, usecols=["datetime"], parse_dates=["datetime"]).datetime
    if datas.empty or datas.isna().any():
        raise SystemExit("Datas ausentes")
    inicio, fim = pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-12")
    if liberar:
        if bloco or datas.min() < inicio or datas.max() >= fim:
            raise SystemExit("Use um arquivo exclusivo do holdout")
    elif bloco:
        if datas.min() < fim:
            raise SystemExit("Separe o bloco virgem antes de avaliar")
    elif datas.max() >= inicio:
        raise SystemExit("Período reservado do WIN, independentemente do nome do CSV")


def registrar(arquivo, bloco):
    pasta = Path(__file__).resolve().parents[1]/"dados"/"reservas"
    pasta.mkdir(parents=True, exist_ok=True)
    nome = "bloco" if bloco else "holdout"
    if not bloco and not (pasta/"bloco.aprovado").is_file():
        raise SystemExit("Sem aprovação escrita do bloco em dados/reservas/bloco.aprovado")
    digest = hashlib.sha256(Path(arquivo).read_bytes()).hexdigest()
    try:
        with (pasta/(nome+".sha256")).open("x") as f:
            f.write(digest+"\n")
    except FileExistsError:
        raise SystemExit("Amostra já utilizada")
