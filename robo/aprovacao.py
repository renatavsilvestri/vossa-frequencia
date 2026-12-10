"""Gravação no histórico oficial depois da aprovação, e registro de recusas.

Uso (rodado pelo GitHub Actions):
  python -m robo.aprovacao aprovar --casa camara --data 2026-12-08
  python -m robo.aprovacao recusa  --casa camara --data 2026-12-08
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

from . import avisos, resumo
from .coletar import BRASILIA, RAIZ, caminho_rascunho, salvar_json

AMBIENTE = {"camara": "aprovacao-camara", "senado": "aprovacao-senado"}


def caminho_historico(casa: str, data: dt.date):
    return RAIZ / "dados" / "historico" / casa / f"{data:%Y}" / f"{data.isoformat()}.json"


def _ler_rascunho(casa: str, data: dt.date) -> dict:
    caminho = caminho_rascunho(casa, data)
    if not caminho.exists():
        raise FileNotFoundError(f"Não há rascunho de {casa} para {data:%d/%m/%Y}.")
    return json.loads(caminho.read_text(encoding="utf-8"))


def aprovar(casa: str, data: dt.date) -> dict:
    """Marca o rascunho como aprovado e grava no histórico oficial."""
    r = _ler_rascunho(casa, data)
    r["aprovacao"].update({"aprovado": True, "recusado": False,
                           "em": dt.datetime.now(BRASILIA).isoformat(timespec="seconds")})
    salvar_json(caminho_rascunho(casa, data), r)
    salvar_json(caminho_historico(casa, data), r)
    return r


def motivo_da_recusa(casa: str) -> tuple[bool, str]:
    """Consulta no GitHub se a execução foi recusada e com qual comentário.

    Devolve (foi_recusada, comentario). Sem recusa registrada, a falha foi técnica
    (ou passaram os 30 dias de espera).
    """
    repositorio = os.environ["GITHUB_REPOSITORY"]
    execucao = os.environ["GITHUB_RUN_ID"]
    pedido = urllib.request.Request(
        f"https://api.github.com/repos/{repositorio}/actions/runs/{execucao}/approvals",
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json", "User-Agent": "vossa-frequencia-robo"})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        revisoes = json.loads(resposta.read())
    for revisao in revisoes:
        ambientes = {a.get("name") for a in revisao.get("environments", [])}
        if revisao.get("state") == "rejected" and AMBIENTE[casa] in ambientes:
            return True, (revisao.get("comment") or "").strip()
    return False, ""


def registrar_recusa(casa: str, data: dt.date) -> str:
    """Anota a recusa no rascunho e numa lista para o Claude Code corrigir a coleta."""
    recusada, comentario = motivo_da_recusa(casa)
    dia = f"{data:%d/%m/%Y}"
    if not recusada:
        return resumo.texto_alerta(casa, data.isoformat(), [
            "A gravação no histórico não terminou, mas não houve recusa. "
            "Pode ser uma falha técnica ou o prazo de 30 dias para aprovar ter passado."])
    r = _ler_rascunho(casa, data)
    motivo = comentario or "(sem motivo escrito)"
    r["aprovacao"].update({"aprovado": False, "recusado": True, "motivo": motivo,
                           "em": dt.datetime.now(BRASILIA).isoformat(timespec="seconds")})
    salvar_json(caminho_rascunho(casa, data), r)
    lista = RAIZ / "dados" / "recusas.jsonl"
    with lista.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps({"casa": casa, "data": data.isoformat(), "motivo": motivo,
                                  "em": r["aprovacao"]["em"]}, ensure_ascii=False) + "\n")
    return (f"{resumo.CASAS[casa]} · {dia}\n\nRecusa registrada. Nada foi gravado no histórico.\n"
            f"Motivo: {motivo}")


def main(argumentos: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    leitor = argparse.ArgumentParser()
    leitor.add_argument("acao", choices=["aprovar", "recusa"])
    leitor.add_argument("--casa", required=True, choices=list(AMBIENTE))
    leitor.add_argument("--data", required=True)
    args = leitor.parse_args(argumentos)
    data = dt.date.fromisoformat(args.data)

    if args.acao == "aprovar":
        aprovar(args.casa, data)
        print(f"{args.casa} {data:%d/%m/%Y}: aprovado e gravado no histórico.")
        return 0

    texto = registrar_recusa(args.casa, data)
    print(texto)
    avisos.avisar(f"Vossa Frequência: {resumo.CASAS[args.casa]} {data:%d/%m/%Y}", texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
