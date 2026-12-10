"""Coleta de presença da Câmara dos Deputados.

Fonte principal: webservice antigo ListarPresencasDia, que traz todos os
deputados em exercício, com presença, ausência e ausência justificada.
Conferência: API nova /eventos/{id}/deputados, que lista só os presentes.
Os motivos dessas escolhas estão em docs/etapa-1-apis-da-camara.md.
"""

from __future__ import annotations

import datetime as dt
import json
import unicodedata
import xml.etree.ElementTree as ET

from .rede import baixar

API = "https://dadosabertos.camara.leg.br/api/v2"
WS = "https://www.camara.leg.br/SitCamaraWS"
URL_DEPUTADOS_ATUAIS = f"{WS}/Deputados.asmx/ObterDeputados"

# Situação do dia, como a Câmara escreve -> como o robô guarda.
SITUACOES_DIA = {
    "Presença": "presente",
    "Ausência": "falta_sem_justificativa",
    "Ausência justificada": "falta_justificada",
}
# Situação em cada sessão (a justificativa só existe para o dia inteiro).
SITUACOES_SESSAO = {"Presença": "presente", "Ausência": "ausente"}
# Situação do dia -> nome do total no rascunho.
TOTAL_DA_SITUACAO = {"presente": "presentes", "falta_justificada": "falta_justificada",
                     "falta_sem_justificativa": "falta_sem_justificativa"}

# O webservice antigo corta o nome do partido em 10 letras.
TAMANHO_MAXIMO_PARTIDO = 10
PARTIDOS_CORTADOS = {"Republican": "Republicanos", "Solidaried": "Solidariedade"}


def corrigir_partido(partido: str) -> str:
    return PARTIDOS_CORTADOS.get(partido, partido)


# ---------------------------------------------------------------- endereços

def url_presencas_dia(data: dt.date) -> str:
    # Os parâmetros vazios são obrigatórios neste serviço.
    return (f"{WS}/sessoesreunioes.asmx/ListarPresencasDia?data={data:%d/%m/%Y}"
            "&numLegislatura=&numMatriculaParlamentar=&siglaPartido=&siglaUF=")


def url_eventos(data: dt.date) -> str:
    # Na API nova, parâmetro vazio dá erro 500: mandar só os preenchidos.
    d = data.isoformat()
    return f"{API}/eventos?dataInicio={d}&dataFim={d}&itens=100"


def url_presentes_evento(id_evento: int) -> str:
    return f"{API}/eventos/{id_evento}/deputados"


def link_evento(id_evento: int) -> str:
    """Página pública da sessão no site da Câmara."""
    return f"https://www.camara.leg.br/evento-legislativo/{id_evento}"


# ------------------------------------------------------------------ leitura

def normalizar_nome(nome: str) -> str:
    """Nome sem acento, em minúsculas e sem espaços sobrando, para comparar fontes."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", nome)
                         if unicodedata.category(c) != "Mn")
    return " ".join(sem_acento.lower().split())


def _texto(elemento: ET.Element, campo: str) -> str:
    return (elemento.findtext(campo) or "").strip()


def ler_presencas_dia(xml_bytes: bytes) -> dict:
    """Lê a resposta do ListarPresencasDia."""
    raiz = ET.fromstring(xml_bytes)
    qtde = _texto(raiz, "qtdeSessoesDia")
    sessoes: dict[str, str] = {}
    parlamentares = []
    for p in raiz.iter("parlamentar"):
        nome_completo = _texto(p, "nomeParlamentar")  # "Nome-PARTIDO/UF"
        nome = nome_completo.rsplit("-", 1)[0].strip() if "-" in nome_completo else nome_completo
        por_sessao = {}
        for s in p.iter("sessaoDia"):
            descricao = _texto(s, "descricao")
            sessoes.setdefault(descricao, _texto(s, "inicio"))
            por_sessao[descricao] = _texto(s, "frequencia")
        parlamentares.append({
            "matricula": int(_texto(p, "carteiraParlamentar")),
            "nome": nome,
            "partido": corrigir_partido(_texto(p, "siglaPartido")),
            "uf": _texto(p, "siglaUF"),
            "frequencia_dia": _texto(p, "descricaoFrequenciaDia"),
            "justificativa": _texto(p, "justificativa") or None,
            "presenca_externa": _texto(p, "presencaExterna"),
            "sessoes": por_sessao,
        })
    return {
        "qtde_sessoes": int(qtde) if qtde else 0,
        "sessoes": [{"descricao": d, "inicio": i} for d, i in sessoes.items()],
        "parlamentares": parlamentares,
    }


def eh_deliberativa(tipo: str) -> bool:
    return "Deliberativa" in tipo and "Não Deliberativa" not in tipo


def ler_sessoes_deliberativas(paginas: list[dict]) -> list[dict]:
    """Das páginas de /eventos, separa as sessões deliberativas do plenário."""
    sessoes = []
    for pagina in paginas:
        for e in pagina.get("dados", []):
            orgaos = {o.get("sigla") for o in e.get("orgaos", [])}
            tipo = e.get("descricaoTipo") or ""
            situacao = e.get("situacao") or ""
            if "PLEN" not in orgaos or not eh_deliberativa(tipo) or "Cancelad" in situacao:
                continue
            sessoes.append({
                "id": e["id"],
                "tipo": tipo,
                "inicio": e.get("dataHoraInicio"),
                "fim": e.get("dataHoraFim"),
                "situacao": situacao,
                "link": link_evento(e["id"]),
            })
    return sorted(sessoes, key=lambda s: s["inicio"] or "")


def sessao_encerrada(sessao: dict) -> bool:
    return "Encerrad" in (sessao.get("situacao") or "")


def ler_presentes_evento(resposta: dict) -> list[dict]:
    return [{"id": d["id"], "nome": d["nome"], "partido": d.get("siglaPartido"),
             "uf": d.get("siglaUf")} for d in resposta.get("dados", [])]


def ler_deputados_atuais(xml_bytes: bytes) -> dict[int, int]:
    """Mapa matrícula (carteira) -> código do deputado na API nova."""
    raiz = ET.fromstring(xml_bytes)
    mapa = {}
    for d in raiz.iter("deputado"):
        matricula, codigo = _texto(d, "matricula"), _texto(d, "ideCadastro")
        if matricula and codigo:
            mapa[int(matricula)] = int(codigo)
    return mapa


# ----------------------------------------------------------------- download

def baixar_eventos(data: dt.date) -> list[dict]:
    """Baixa todas as páginas de /eventos do dia."""
    paginas, url = [], url_eventos(data)
    while url:
        pagina = json.loads(baixar(url, json=True))
        paginas.append(pagina)
        url = next((l["href"] for l in pagina.get("links", []) if l.get("rel") == "next"), None)
    return paginas


def baixar_dia(data: dt.date) -> dict:
    """Baixa tudo o que a coleta de um dia precisa. Devolve os dados brutos."""
    paginas_eventos = baixar_eventos(data)
    sessoes = ler_sessoes_deliberativas(paginas_eventos)
    presentes = {s["id"]: json.loads(baixar(url_presentes_evento(s["id"]), json=True))
                 for s in sessoes if sessao_encerrada(s)}
    return {
        "presencas_xml": baixar(url_presencas_dia(data)),
        "eventos": paginas_eventos,
        "presentes_por_evento": presentes,
        "deputados_atuais_xml": baixar(URL_DEPUTADOS_ATUAIS),
    }


# ----------------------------------------------------------------- montagem

def ligar_sessoes(presencas: dict, sessoes: list[dict],
                  presentes_por_sessao: dict[int, list[dict]]) -> dict[str, int | None]:
    """Liga cada sessão do webservice antigo à sessão da API nova com os mesmos presentes.

    Os horários das duas fontes não batem (etapa 1), então a ligação é feita
    pelo conjunto de presentes. Sessão sem par fica com None.
    """
    conjuntos_novos = {s["id"]: {normalizar_nome(p["nome"]) for p in presentes_por_sessao.get(s["id"], [])}
                       for s in sessoes}
    livres = list(conjuntos_novos)
    ligacoes: dict[str, int | None] = {}
    for sessao in presencas["sessoes"]:
        descricao = sessao["descricao"]
        conjunto = {normalizar_nome(p["nome"]) for p in presencas["parlamentares"]
                    if p["sessoes"].get(descricao) == "Presença"}
        par = next((i for i in livres if conjuntos_novos[i] == conjunto), None)
        if par is not None:
            livres.remove(par)
        ligacoes[descricao] = par
    return ligacoes


def montar_rascunho(data: dt.date, presencas: dict, sessoes: list[dict],
                    presentes_por_sessao: dict[int, list[dict]],
                    mapa_ids: dict[int, int]) -> dict:
    """Junta as duas fontes num registro do dia, ainda sem as conferências."""
    ligacoes = ligar_sessoes(presencas, sessoes, presentes_por_sessao)
    por_id = {s["id"]: s for s in sessoes}
    nome_para_id = {normalizar_nome(p["nome"]): p["id"]
                    for lista in presentes_por_sessao.values() for p in lista}

    def chave_sessao(descricao: str) -> str:
        par = ligacoes.get(descricao)
        return str(par) if par is not None else descricao

    parlamentares = []
    for p in presencas["parlamentares"]:
        parlamentares.append({
            "id": mapa_ids.get(p["matricula"]) or nome_para_id.get(normalizar_nome(p["nome"])),
            "matricula": p["matricula"],
            "nome": p["nome"],
            "partido": p["partido"],
            "uf": p["uf"],
            "situacao": SITUACOES_DIA.get(p["frequencia_dia"], f"desconhecida: {p['frequencia_dia']}"),
            "justificativa": p["justificativa"],
            "sessoes": {chave_sessao(d): SITUACOES_SESSAO.get(f, f"desconhecida: {f}")
                        for d, f in p["sessoes"].items()},
        })

    lista_sessoes = []
    for s in presencas["sessoes"]:
        par = ligacoes[s["descricao"]]
        nova = por_id.get(par, {})
        lista_sessoes.append({
            "id_evento": par,
            "descricao": s["descricao"],
            "tipo": nova.get("tipo"),
            "inicio": nova.get("inicio"),
            "fim": nova.get("fim"),
            "presentes": sum(1 for p in presencas["parlamentares"]
                             if p["sessoes"].get(s["descricao"]) == "Presença"),
            "presentes_na_conferencia": len(presentes_por_sessao.get(par, [])) if par else None,
            "link": nova.get("link"),
        })
    lista_sessoes.sort(key=lambda s: s["inicio"] or "")
    sem_par = [s for s in sessoes if s["id"] not in ligacoes.values()]

    totais = {"em_exercicio": len(parlamentares), "presentes": 0,
              "falta_justificada": 0, "falta_sem_justificativa": 0}
    for p in parlamentares:
        if p["situacao"] in TOTAL_DA_SITUACAO:
            totais[TOTAL_DA_SITUACAO[p["situacao"]]] += 1

    return {
        "casa": "camara",
        "data": data.isoformat(),
        # Segunda e sexta: presença pode ser registrada pelo aplicativo Infoleg.
        "presenca_pelo_aplicativo_possivel": data.weekday() in (0, 4),
        "qtde_sessoes_fonte_principal": presencas["qtde_sessoes"],
        "sessoes": lista_sessoes,
        "sessoes_da_conferencia_sem_par": sem_par,
        "totais": totais,
        "parlamentares": parlamentares,
        "fontes": {
            "presenca": url_presencas_dia(data),
            "sessoes": url_eventos(data),
        },
    }
