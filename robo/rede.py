"""Acesso às APIs oficiais, com novas tentativas quando o serviço falha."""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request

AGENTE = "vossa-frequencia-robo/1.0"


class ErroDeRede(Exception):
    """A fonte oficial não respondeu mesmo depois de várias tentativas."""


def baixar(url: str, json: bool = False, tentativas: int = 4,
           esperas: tuple[int, ...] = (3, 10, 30), tempo_limite: int = 90) -> bytes:
    """Baixa uma URL e devolve os bytes.

    O webservice antigo da Câmara às vezes falha e funciona na tentativa
    seguinte (visto na etapa 1), por isso há novas tentativas com espera.
    """
    cabecalhos = {"User-Agent": AGENTE}
    if json:
        cabecalhos["Accept"] = "application/json"
    ultimo_erro: Exception | None = None
    for tentativa in range(tentativas):
        try:
            pedido = urllib.request.Request(url, headers=cabecalhos)
            with urllib.request.urlopen(pedido, timeout=tempo_limite) as resposta:
                return resposta.read()
        except urllib.error.HTTPError as erro:
            ultimo_erro = erro
            # Erro 4xx (menos 429) é pedido errado: tentar de novo não adianta.
            if 400 <= erro.code < 500 and erro.code != 429:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.HTTPException) as erro:
            ultimo_erro = erro
        if tentativa < tentativas - 1:
            time.sleep(esperas[min(tentativa, len(esperas) - 1)])
    raise ErroDeRede(
        f"Não consegui acessar {url} depois de {tentativas} tentativas ({ultimo_erro})."
    )
