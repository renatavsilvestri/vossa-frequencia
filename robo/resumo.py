"""Textos do resumo e do alerta, pensados para ler no celular."""

from __future__ import annotations

import datetime as dt

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
CASAS = {"camara": "CÂMARA", "senado": "SENADO"}


def _data_extenso(data_iso: str) -> str:
    data = dt.date.fromisoformat(data_iso)
    return f"{DIAS[data.weekday()]}, {data:%d/%m/%Y}"


def _hora(data_hora: str | None) -> str:
    if not data_hora:
        return "?"
    return data_hora[11:16].replace(":", "h")


def nome_formatado(p: dict) -> str:
    """Formato da cartilha: Nome (PARTIDO-UF)."""
    return f"{p['nome']} ({p['partido']}-{p['uf']})"


def texto_resumo(r: dict) -> str:
    t = r["totais"]
    linhas = [f"{CASAS[r['casa']]} · {_data_extenso(r['data'])}", ""]
    for s in r["sessoes"]:
        linhas.append(f"{s['tipo']}, {_hora(s['inicio'])} às {_hora(s['fim'])}: "
                      f"{s['presentes']} presentes")
    if len(r["sessoes"]) > 1:
        linhas.append("Houve mais de uma sessão. A contagem do dia é a oficial: "
                      "quem foi a pelo menos uma conta como presente.")
    linhas += [
        "",
        f"Em exercício: {t['em_exercicio']}",
        f"Presentes: {t['presentes']}",
        f"Faltas com justificativa enviada: {t['falta_justificada']}",
        f"Faltas sem justificativa: {t['falta_sem_justificativa']}",
    ]
    if r.get("presenca_pelo_aplicativo_possivel"):
        linhas += ["", "Atenção: neste dia a presença pode ser registrada pelo aplicativo, "
                       "sem ir ao plenário."]

    for situacao, titulo in (("falta_sem_justificativa", "Sem justificativa"),
                             ("falta_justificada", "Justificativa enviada")):
        nomes = sorted(nome_formatado(p) for p in r["parlamentares"] if p["situacao"] == situacao)
        if nomes:
            linhas += ["", f"{titulo} ({len(nomes)}):"] + [f"- {n}" for n in nomes]

    mudancas = r.get("mudancas_desde_coleta_anterior") or []
    if mudancas:
        linhas += ["", f"Mudou desde a coleta anterior ({len(mudancas)}):"]
        linhas += [f"- {m['nome']}: {m['antes']} -> {m['depois']}" for m in mudancas]

    conferencias = r.get("conferencias", [])
    passaram = sum(1 for c in conferencias if c["ok"])
    linhas += ["", f"Conferências: {passaram} de {len(conferencias)} passaram."]
    linhas += ["", "Fonte oficial:"] + [f"- {s['link']}" for s in r["sessoes"] if s["link"]]
    return "\n".join(linhas)


O_QUE_FAZER_PADRAO = ("nada por enquanto. O robô tenta de novo na próxima coleta. "
                      "Se o alerta se repetir, abra o Claude Code e mostre esta mensagem.")


def texto_alerta(casa: str, data_iso: str, motivos: list[str],
                 o_que_fazer: str = O_QUE_FAZER_PADRAO) -> str:
    linhas = [f"ALERTA · {CASAS[casa]} · {_data_extenso(data_iso)}", "",
              "A coleta parou e nada foi gravado.", "", "Motivo:"]
    linhas += [f"- {m}" for m in motivos]
    linhas += ["", f"O que fazer: {o_que_fazer}"]
    return "\n".join(linhas)


def texto_sem_sessao(casa: str, data_iso: str) -> str:
    return (f"{CASAS[casa]} · {_data_extenso(data_iso)}\n\n"
            "Sem sessão deliberativa. Nada a aprovar.")


def texto_aguardando(casa: str, data_iso: str, motivo: str) -> str:
    return (f"{CASAS[casa]} · {_data_extenso(data_iso)}\n\n"
            f"Ainda não dá para fechar o dia: {motivo}\n"
            "O robô tenta de novo na próxima coleta.")
