"""Envio dos avisos: WhatsApp (CallMeBot) e, se falhar, e-mail.

Os dados de acesso vêm de variáveis de ambiente, que no GitHub ficam em
Settings > Secrets and variables > Actions. Nunca escreva esses dados no código.

- CALLMEBOT_TELEFONE: seu número com DDI e DDD, ex.: +5511999998888
- CALLMEBOT_CHAVE:    a apikey que o CallMeBot mandou no WhatsApp
- EMAIL_REMETENTE:    conta Gmail que envia (pode ser a sua)
- EMAIL_SENHA_APP:    "senha de app" do Gmail (não é a senha normal)
- EMAIL_DESTINO:      quem recebe (se vazio, usa o remetente)
"""

from __future__ import annotations

import os
import smtplib
import urllib.parse
from email.message import EmailMessage

from .rede import ErroDeRede, baixar

URL_CALLMEBOT = "https://api.callmebot.com/whatsapp.php"
# O CallMeBot não informa limite de tamanho; mensagens longas são divididas por segurança.
TAMANHO_MAXIMO_WHATSAPP = 1500


def _partes(texto: str, tamanho: int = TAMANHO_MAXIMO_WHATSAPP) -> list[str]:
    """Divide o texto em pedaços, sempre quebrando no fim de uma linha."""
    partes, atual = [], ""
    for linha in texto.splitlines():
        if atual and len(atual) + len(linha) + 1 > tamanho:
            partes.append(atual)
            atual = ""
        atual = f"{atual}\n{linha}" if atual else linha
    if atual:
        partes.append(atual)
    if len(partes) > 1:
        partes = [f"({i}/{len(partes)})\n{p}" for i, p in enumerate(partes, 1)]
    return partes


def whatsapp_configurado() -> bool:
    return bool(os.environ.get("CALLMEBOT_TELEFONE") and os.environ.get("CALLMEBOT_CHAVE"))


def email_configurado() -> bool:
    return bool(os.environ.get("EMAIL_REMETENTE") and os.environ.get("EMAIL_SENHA_APP"))


def enviar_whatsapp(texto: str) -> None:
    telefone = os.environ["CALLMEBOT_TELEFONE"]
    chave = os.environ["CALLMEBOT_CHAVE"]
    for parte in _partes(texto):
        consulta = urllib.parse.urlencode({"phone": telefone, "text": parte, "apikey": chave})
        resposta = baixar(f"{URL_CALLMEBOT}?{consulta}", tentativas=3).decode("utf-8", "replace")
        # O CallMeBot responde 200 mesmo em alguns erros (ex.: chave inválida);
        # quando dá certo, o texto diz que a mensagem entrou na fila ("queued").
        # [confirmar no primeiro envio real com a chave dela]
        texto_resposta = resposta.lower()
        if "queued" not in texto_resposta and "sent" not in texto_resposta:
            raise ErroDeRede(f"O CallMeBot não confirmou o envio: {resposta[:200]}")


def enviar_email(assunto: str, texto: str) -> None:
    remetente = os.environ["EMAIL_REMETENTE"]
    destino = os.environ.get("EMAIL_DESTINO") or remetente
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = remetente
    mensagem["To"] = destino
    mensagem.set_content(texto)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as servidor:
        servidor.login(remetente, os.environ["EMAIL_SENHA_APP"])
        servidor.send_message(mensagem)


def avisar(assunto: str, texto: str) -> list[str]:
    """Manda o aviso. Devolve os canais que funcionaram (lista vazia = nenhum).

    Ordem: WhatsApp; se não estiver configurado ou falhar, e-mail.
    Os erros de cada canal são mostrados no registro da execução.
    """
    canais = []
    if whatsapp_configurado():
        try:
            enviar_whatsapp(texto)
            canais.append("whatsapp")
        except Exception as erro:  # qualquer falha aqui deve cair no e-mail
            print(f"[aviso] WhatsApp falhou: {erro}")
    if not canais and email_configurado():
        try:
            enviar_email(assunto, texto)
            canais.append("email")
        except Exception as erro:
            print(f"[aviso] E-mail falhou: {erro}")
    return canais
