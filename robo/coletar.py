"""Coleta de um dia.

Uso:  python -m robo.coletar --data 2026-12-08
      python -m robo.coletar            (sem --data: usa a data de hoje, horário de Brasília)

Resultado possível:
- ok:          dados conferidos e gravados como rascunho, esperando aprovação;
- sem_sessao:  não houve sessão deliberativa;
- aguardando:  a sessão ainda não terminou ou a lista ainda não saiu;
- falhou:      alguma conferência falhou ou a fonte não respondeu. Nada é gravado
               como rascunho; os dados brutos e o motivo ficam guardados.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tomllib
from pathlib import Path

from . import camara, conferencia, resumo
from .rede import ErroDeRede

RAIZ = Path(__file__).resolve().parent.parent
BRASILIA = dt.timezone(dt.timedelta(hours=-3))


def ler_config() -> dict:
    with open(RAIZ / "config.toml", "rb") as arquivo:
        return tomllib.load(arquivo)


def caminho_rascunho(casa: str, data: dt.date) -> Path:
    return RAIZ / "dados" / "rascunho" / casa / f"{data:%Y}" / f"{data.isoformat()}.json"


def salvar_json(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def salvar_bruto(data: dt.date, bruto: dict, agora: dt.datetime) -> Path:
    """Guarda o que as fontes devolveram, para conferir depois se algo der errado."""
    pasta = RAIZ / "dados" / "bruto" / "camara" / data.isoformat() / agora.strftime("%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "presencas-dia.xml").write_bytes(bruto["presencas_xml"])
    (pasta / "deputados-atuais.xml").write_bytes(bruto["deputados_atuais_xml"])
    (pasta / "eventos.json").write_text(json.dumps(bruto["eventos"], ensure_ascii=False), encoding="utf-8")
    for id_evento, resposta in bruto["presentes_por_evento"].items():
        (pasta / f"presentes-evento-{id_evento}.json").write_text(
            json.dumps(resposta, ensure_ascii=False), encoding="utf-8")
    return pasta


def coletar_camara(data: dt.date, salvar: bool = True) -> dict:
    config = ler_config()
    limites = config.get("conferencias", {}).get("camara", {})
    agora = dt.datetime.now(BRASILIA)
    iso = data.isoformat()

    try:
        bruto = camara.baixar_dia(data)
    except ErroDeRede as erro:
        return {"status": "falhou", "texto": resumo.texto_alerta("camara", iso, [str(erro)])}
    if salvar:
        salvar_bruto(data, bruto, agora)

    presencas = camara.ler_presencas_dia(bruto["presencas_xml"])
    sessoes = camara.ler_sessoes_deliberativas(bruto["eventos"])

    if not sessoes and presencas["qtde_sessoes"] == 0:
        return {"status": "sem_sessao", "texto": resumo.texto_sem_sessao("camara", iso)}
    if any(not camara.sessao_encerrada(s) for s in sessoes):
        return {"status": "aguardando",
                "texto": resumo.texto_aguardando("camara", iso, "a sessão ainda não terminou.")}
    if presencas["qtde_sessoes"] == 0:
        return {"status": "aguardando",
                "texto": resumo.texto_aguardando(
                    "camara", iso, "a Câmara ainda não publicou a lista de presença.")}

    presentes = {i: camara.ler_presentes_evento(r) for i, r in bruto["presentes_por_evento"].items()}
    mapa_ids = camara.ler_deputados_atuais(bruto["deputados_atuais_xml"])
    rascunho = camara.montar_rascunho(data, presencas, sessoes, presentes, mapa_ids)

    caminho = caminho_rascunho("camara", data)
    anterior = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else None
    checagens = conferencia.conferir(rascunho, anterior, limites)

    rascunho["coletado_em"] = agora.isoformat(timespec="seconds")
    rascunho["conferencias"] = [c.como_dict() for c in checagens]
    rascunho["mudancas_desde_coleta_anterior"] = (
        conferencia.comparar(anterior, rascunho) if anterior else [])
    rascunho["aprovacao"] = {
        "necessaria": config["geral"].get("modo_aprovacao", "sim") == "sim",
        "aprovado": False,
    }

    falhas = [c for c in checagens if not c.ok]
    if falhas:
        if salvar:
            salvar_json(RAIZ / "dados" / "falhas" / "camara" /
                        f"{iso}-{agora:%H%M%S}.json", rascunho)
        motivos = [f"{c.nome}: {c.detalhe}" for c in falhas]
        return {"status": "falhou", "texto": resumo.texto_alerta("camara", iso, motivos),
                "rascunho": rascunho}

    if salvar:
        salvar_json(caminho, rascunho)
    return {"status": "ok", "texto": resumo.texto_resumo(rascunho), "rascunho": rascunho}


def main(argumentos: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    leitor = argparse.ArgumentParser(description="Coleta a presença de um dia.")
    leitor.add_argument("--data", help="dia no formato AAAA-MM-DD (padrão: hoje)")
    leitor.add_argument("--casa", default="camara", choices=["camara"])
    leitor.add_argument("--sem-salvar", action="store_true", help="só mostra, não grava nada")
    args = leitor.parse_args(argumentos)

    data = dt.date.fromisoformat(args.data) if args.data else dt.datetime.now(BRASILIA).date()
    resultado = coletar_camara(data, salvar=not args.sem_salvar)

    print(resultado["texto"])
    print(f"\n[situação: {resultado['status']}]")
    if not args.sem_salvar:
        saida = RAIZ / "saida" / f"{args.casa}-{data.isoformat()}.txt"
        saida.parent.mkdir(exist_ok=True)
        saida.write_text(resultado["texto"], encoding="utf-8")
    return 1 if resultado["status"] == "falhou" else 0


if __name__ == "__main__":
    sys.exit(main())
