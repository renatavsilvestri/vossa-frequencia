"""Uma rodada do robô agendado.

  python -m robo.rodada --momento noite   (22h: prévia do dia, sem pedir aprovação)
  python -m robo.rodada --momento manha   (7h: versão final do dia anterior, pede aprovação)
  python -m robo.rodada --momento manha --data 2026-12-08   (refazer um dia)

Por que a aprovação só de manhã: a coleta das 7h pega as justificativas que
entram tarde e as sessões que passam da meia-noite (como a de 09/12/2026).
Assim chega um único pedido de aprovação por Casa por dia.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

from . import avisos, resumo
from .aprovacao import aprovar
from .coletar import BRASILIA, RAIZ, coletar_camara, ler_config

COLETORES = {"camara": coletar_camara}


def lembretes(agora: dt.datetime, ignorar: tuple[str, str] | None = None) -> list[str]:
    """Rascunhos esperando aprovação há mais de 24 horas."""
    pendentes = []
    for arquivo in sorted((RAIZ / "dados" / "rascunho").glob("*/*/*.json")):
        r = json.loads(arquivo.read_text(encoding="utf-8"))
        a = r.get("aprovacao", {})
        if not a.get("necessaria") or a.get("aprovado") or a.get("recusado"):
            continue
        if ignorar == (r["casa"], r["data"]):
            continue
        coletado = dt.datetime.fromisoformat(r["coletado_em"])
        if agora - coletado > dt.timedelta(hours=24):
            data = dt.date.fromisoformat(r["data"])
            pendentes.append(f"{resumo.CASAS[r['casa']]} de {data:%d/%m/%Y}")
    return pendentes


def escrever_saida_github(nome: str, valor: str) -> None:
    caminho = os.environ.get("GITHUB_OUTPUT")
    if caminho:
        with open(caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write(f"{nome}={valor}\n")


def escrever_resumo_github(texto: str) -> None:
    """Mostra o texto na página da execução no GitHub (útil se os avisos falharem)."""
    caminho = os.environ.get("GITHUB_STEP_SUMMARY")
    if caminho:
        with open(caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write("```\n" + texto + "\n```\n\n")


def rodar(momento: str, data: dt.date | None = None) -> int:
    config = ler_config()
    agora = dt.datetime.now(BRASILIA)
    if data is None:
        data = agora.date() if momento == "noite" else agora.date() - dt.timedelta(days=1)
    modo_aprovacao = config["geral"].get("modo_aprovacao", "sim") == "sim"
    link = os.environ.get("LINK_EXECUCAO", "")
    escrever_saida_github("data", data.isoformat())

    mensagens = []
    for casa in config["geral"]["casas_ativas"]:
        resultado = COLETORES[casa](data)
        status, texto = resultado["status"], resultado["texto"]
        pedir_aprovacao = False
        print(f"[{casa}] {status}")

        if status == "falhou":
            mensagens.append(texto)
        elif status == "sem_sessao":
            pass  # dia sem sessão: registra na execução, sem mandar mensagem
        elif status == "aguardando":
            if momento == "manha":  # às 7h do dia seguinte já devia estar publicado
                mensagens.append(resumo.texto_alerta(
                    casa, data.isoformat(),
                    ["às 7h a Câmara ainda não tinha publicado a lista de presença."],
                    "mais tarde, no GitHub, abra Actions > Coleta diária > Run workflow "
                    f"e preencha a data {data.isoformat()}."))
        elif momento == "noite":
            mensagens.append("PRÉVIA (a versão para aprovar chega às 7h)\n\n" + texto)
        elif modo_aprovacao:
            pedir_aprovacao = True
            mensagens.append("PARA APROVAR\n\n" + texto +
                             (f"\n\nAprovar ou recusar:\n{link}" if link else ""))
        else:
            aprovar(casa, data)
            mensagens.append("GRAVADO (modo automático)\n\n" + texto)
        escrever_saida_github(f"aprovar_{casa}", "true" if pedir_aprovacao else "false")
        escrever_resumo_github(f"[{casa}: {status}]\n\n{texto}")

    if momento == "manha":
        pendentes = lembretes(agora)
        if pendentes:
            mensagens.append("LEMBRETE: ainda falta aprovar ou recusar:\n" +
                             "\n".join(f"- {p}" for p in pendentes) +
                             "\n\nNada é publicado sem a sua resposta.")

    if not mensagens:
        print("Nada a avisar nesta rodada.")
        return 0
    texto_final = "\n\n----------\n\n".join(mensagens)
    print(texto_final)
    canais = avisos.avisar(f"Vossa Frequência: {data:%d/%m/%Y}", texto_final)
    if not canais:
        # Faz a execução falhar: o GitHub manda e-mail avisando, e o texto fica na página da execução.
        print("ERRO: nenhum aviso foi entregue (WhatsApp e e-mail falharam ou não estão configurados).")
        return 1
    print(f"Aviso entregue por: {', '.join(canais)}")
    return 0


def main(argumentos: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    leitor = argparse.ArgumentParser(description="Uma rodada do robô agendado.")
    leitor.add_argument("--momento", required=True, choices=["noite", "manha"])
    leitor.add_argument("--data", help="AAAA-MM-DD (padrão: hoje à noite, ontem de manhã)")
    args = leitor.parse_args(argumentos)
    data = dt.date.fromisoformat(args.data) if args.data else None
    return rodar(args.momento, data)


if __name__ == "__main__":
    sys.exit(main())
