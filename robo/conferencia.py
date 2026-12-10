"""Conferência automática dos dados (seção 4 da especificação).

O robô nunca segue com um dado que não passou em todas as checagens.
Cada checagem explica o resultado em português simples, porque o texto
vai direto para o aviso no celular.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass

from .camara import PARTIDOS_CORTADOS, TAMANHO_MAXIMO_PARTIDO, normalizar_nome

LIMITES_PADRAO = {
    "em_exercicio_minimo": 490,
    "em_exercicio_maximo": 513,
    "maximo_de_mudancas": 15,
}


@dataclass
class Checagem:
    nome: str
    ok: bool
    detalhe: str

    def como_dict(self) -> dict:
        return asdict(self)


def _nomes(lista: list[str], limite: int = 5) -> str:
    texto = ", ".join(lista[:limite])
    return texto + (f" e mais {len(lista) - limite}" if len(lista) > limite else "")


def situacoes_conhecidas(r: dict) -> Checagem:
    estranhos = [f"{p['nome']} ({p['situacao']})" for p in r["parlamentares"]
                 if p["situacao"].startswith("desconhecida")
                 or any(v.startswith("desconhecida") for v in p["sessoes"].values())]
    if estranhos:
        return Checagem("Situações conhecidas", False,
                        f"A Câmara usou uma situação que o robô não conhece: {_nomes(estranhos)}.")
    return Checagem("Situações conhecidas", True,
                    "Todos estão como presente, falta justificada ou falta sem justificativa.")


def soma_bate(r: dict, limites: dict) -> Checagem:
    t = r["totais"]
    ausentes = t["falta_justificada"] + t["falta_sem_justificativa"]
    soma = t["presentes"] + ausentes
    minimo, maximo = limites["em_exercicio_minimo"], limites["em_exercicio_maximo"]
    if soma != t["em_exercicio"]:
        return Checagem("Presentes + ausentes = em exercício", False,
                        f"{t['presentes']} presentes + {ausentes} ausentes = {soma}, "
                        f"mas há {t['em_exercicio']} deputados em exercício.")
    if not minimo <= t["em_exercicio"] <= maximo:
        return Checagem("Presentes + ausentes = em exercício", False,
                        f"A lista tem {t['em_exercicio']} deputados em exercício; "
                        f"o esperado é entre {minimo} e {maximo}.")
    return Checagem("Presentes + ausentes = em exercício", True,
                    f"{t['presentes']} + {ausentes} = {t['em_exercicio']}.")


def sem_repeticao(r: dict) -> Checagem:
    matriculas = Counter(p["matricula"] for p in r["parlamentares"])
    nomes = Counter(normalizar_nome(p["nome"]) for p in r["parlamentares"])
    repetidos = sorted({str(m) for m, n in matriculas.items() if n > 1}
                       | {nome for nome, n in nomes.items() if n > 1})
    if repetidos:
        return Checagem("Ninguém aparece duas vezes", False,
                        f"Aparecem mais de uma vez: {_nomes(repetidos)}.")
    return Checagem("Ninguém aparece duas vezes", True, "Nenhum nome repetido.")


def partidos_completos(r: dict) -> Checagem:
    """O webservice antigo corta o partido em 10 letras; os casos conhecidos são corrigidos."""
    nome = "Partidos com nome completo"
    corrigidos = set(PARTIDOS_CORTADOS.values())
    cortados = sorted({p["partido"] for p in r["parlamentares"]
                       if len(p["partido"]) >= TAMANHO_MAXIMO_PARTIDO
                       and p["partido"] not in corrigidos})
    sem_partido = [p["nome"] for p in r["parlamentares"] if not p["partido"] or not p["uf"]]
    if cortados:
        return Checagem(nome, False, f"Partido com nome possivelmente cortado pela Câmara: "
                                     f"{_nomes(cortados)}. É preciso ensinar o nome completo ao robô.")
    if sem_partido:
        return Checagem(nome, False, f"Sem partido ou UF: {_nomes(sem_partido)}.")
    return Checagem(nome, True, "Todos com partido e UF completos.")


def sessoes_completas(r: dict) -> Checagem:
    nome = "Sessões com tipo e horário"
    qtde = r["qtde_sessoes_fonte_principal"]
    if qtde != len(r["sessoes"]):
        return Checagem(nome, False, f"A Câmara diz que houve {qtde} sessões, "
                                     f"mas a lista de presença traz {len(r['sessoes'])}.")
    sem_dados = [s["descricao"] for s in r["sessoes"] if not s["tipo"] or not s["inicio"]]
    if sem_dados:
        return Checagem(nome, False, f"Sem tipo ou horário: {_nomes(sem_dados)}.")
    if r["sessoes_da_conferencia_sem_par"]:
        ids = [str(s["id"]) for s in r["sessoes_da_conferencia_sem_par"]]
        return Checagem(nome, False, "A API nova tem sessões deliberativas que não aparecem "
                                     f"na lista de presença: {_nomes(ids)}.")
    return Checagem(nome, True, f"{qtde} sessão(ões) deliberativa(s), todas com tipo e horário.")


def fontes_concordam(r: dict) -> Checagem:
    nome = "As duas fontes da Câmara concordam"
    problemas = []
    for s in r["sessoes"]:
        if s["id_evento"] is None:
            problemas.append(f"{s['descricao']} ({s['presentes']} presentes) não bate com nenhuma "
                             "sessão da API nova")
    if problemas:
        return Checagem(nome, False, "; ".join(problemas) + ".")
    detalhes = ", ".join(f"{s['presentes']} = {s['presentes_na_conferencia']}" for s in r["sessoes"])
    return Checagem(nome, True, f"Mesmos presentes, nome a nome ({detalhes}).")


def presenca_do_dia_coerente(r: dict) -> Checagem:
    """Quem foi a pelo menos uma sessão do dia deve estar como presente no dia."""
    incoerentes = []
    for p in r["parlamentares"]:
        foi_a_alguma = any(v == "presente" for v in p["sessoes"].values())
        if (p["situacao"] == "presente") != foi_a_alguma:
            incoerentes.append(p["nome"])
    if incoerentes:
        return Checagem("Presença do dia coerente com as sessões", False,
                        f"Situação do dia não bate com as sessões: {_nomes(incoerentes)}.")
    return Checagem("Presença do dia coerente com as sessões", True,
                    "Quem está como presente foi a pelo menos uma sessão.")


def comparar(anterior: dict, atual: dict) -> list[dict]:
    """Lista quem mudou de situação desde a coleta anterior do mesmo dia."""
    antes = {p["matricula"]: p for p in anterior["parlamentares"]}
    depois = {p["matricula"]: p for p in atual["parlamentares"]}
    mudancas = []
    for m in sorted(antes.keys() | depois.keys()):
        a, d = antes.get(m), depois.get(m)
        situacao_a = a["situacao"] if a else "fora da lista"
        situacao_d = d["situacao"] if d else "fora da lista"
        if situacao_a != situacao_d:
            mudancas.append({"nome": (d or a)["nome"], "antes": situacao_a, "depois": situacao_d})
    return mudancas


def mudancas_aceitaveis(mudancas: list[dict], limites: dict) -> Checagem:
    nome = "Comparação com a coleta anterior"
    maximo = limites["maximo_de_mudancas"]
    if len(mudancas) > maximo:
        return Checagem(nome, False, f"{len(mudancas)} deputados mudaram de situação desde a coleta "
                                     f"anterior (o limite é {maximo}). Pode ser erro na fonte.")
    if not mudancas:
        return Checagem(nome, True, "Nada mudou desde a coleta anterior.")
    return Checagem(nome, True, f"{len(mudancas)} mudança(s) desde a coleta anterior, dentro do limite.")


def conferir(r: dict, anterior: dict | None = None, limites: dict | None = None) -> list[Checagem]:
    limites = {**LIMITES_PADRAO, **(limites or {})}
    checagens = [
        situacoes_conhecidas(r),
        soma_bate(r, limites),
        sem_repeticao(r),
        partidos_completos(r),
        sessoes_completas(r),
        fontes_concordam(r),
        presenca_do_dia_coerente(r),
    ]
    if anterior is not None:
        checagens.append(mudancas_aceitaveis(comparar(anterior, r), limites))
    return checagens
