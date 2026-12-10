"""Testes da etapa 3: avisos, rodada agendada, aprovação e lembretes.

Nenhum teste manda mensagem de verdade nem acessa a internet.
"""

import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robo import aprovacao, avisos, coletar, rodada
from robo.coletar import BRASILIA
from robo.rede import ErroDeRede

CONFIG = {"geral": {"modo_aprovacao": "sim", "casas_ativas": ["camara"]}}


def rascunho(data="2026-12-08", coletado_em=None, **aprovacao_extra):
    coletado_em = coletado_em or dt.datetime.now(BRASILIA).isoformat(timespec="seconds")
    return {"casa": "camara", "data": data, "coletado_em": coletado_em,
            "aprovacao": {"necessaria": True, "aprovado": False, **aprovacao_extra}}


class PastaTemporaria(unittest.TestCase):
    """Troca a pasta do projeto por uma pasta vazia durante cada teste."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        for modulo in (coletar, aprovacao, rodada):
            remendo = mock.patch.object(modulo, "RAIZ", self.raiz)
            remendo.start()
            self.addCleanup(remendo.stop)
        self.saida = self.raiz / "saida_github.txt"
        ambiente = mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.saida),
                                                "LINK_EXECUCAO": "https://exemplo/run/1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.addCleanup(self._pasta.cleanup)

    def gravar_rascunho(self, r):
        caminho = coletar.caminho_rascunho(r["casa"], dt.date.fromisoformat(r["data"]))
        coletar.salvar_json(caminho, r)
        return caminho


class Avisos(unittest.TestCase):
    def test_mensagem_longa_e_dividida_no_fim_das_linhas(self):
        texto = "\n".join(f"- Deputado número {i} (PL-SP)" for i in range(200))
        partes = avisos._partes(texto, tamanho=500)
        self.assertGreater(len(partes), 1)
        self.assertTrue(partes[0].startswith(f"(1/{len(partes)})"))
        self.assertIn("- Deputado número 199 (PL-SP)", partes[-1])

    def test_whatsapp_falhando_cai_no_email(self):
        ambiente = {"CALLMEBOT_TELEFONE": "+5511900000000", "CALLMEBOT_CHAVE": "1",
                    "EMAIL_REMETENTE": "robo@exemplo.com", "EMAIL_SENHA_APP": "x"}
        with mock.patch.dict(os.environ, ambiente), \
             mock.patch.object(avisos, "enviar_whatsapp", side_effect=ErroDeRede("fora do ar")), \
             mock.patch.object(avisos, "enviar_email") as email:
            self.assertEqual(avisos.avisar("assunto", "texto"), ["email"])
            email.assert_called_once()

    def test_sem_nada_configurado_nenhum_canal(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(avisos.avisar("assunto", "texto"), [])

    def test_resposta_do_callmebot_conferida(self):
        ambiente = {"CALLMEBOT_TELEFONE": "+5511900000000", "CALLMEBOT_CHAVE": "1"}
        with mock.patch.dict(os.environ, ambiente):
            with mock.patch.object(avisos, "baixar", return_value=b"Message queued. You will receive it"):
                avisos.enviar_whatsapp("oi")
            with mock.patch.object(avisos, "baixar", return_value=b"APIKey is invalid"):
                with self.assertRaises(ErroDeRede):
                    avisos.enviar_whatsapp("oi")


class Rodada(PastaTemporaria):
    def rodar(self, momento, status, canais=("whatsapp",)):
        resultado = {"status": status, "texto": "RESUMO DO DIA"}
        with mock.patch.dict(rodada.COLETORES, {"camara": lambda data: resultado}), \
             mock.patch.object(rodada, "ler_config", return_value=CONFIG), \
             mock.patch.object(rodada.avisos, "avisar", return_value=list(canais)) as avisar:
            codigo = rodada.rodar(momento, dt.date(2026, 12, 8))
        saida = self.saida.read_text(encoding="utf-8") if self.saida.exists() else ""
        mensagem = avisar.call_args[0][1] if avisar.called else None
        return codigo, saida, mensagem

    def test_manha_com_dia_ok_pede_aprovacao_com_link(self):
        codigo, saida, mensagem = self.rodar("manha", "ok")
        self.assertEqual(codigo, 0)
        self.assertIn("aprovar_camara=true", saida)
        self.assertIn("PARA APROVAR", mensagem)
        self.assertIn("https://exemplo/run/1", mensagem)

    def test_noite_manda_previa_sem_pedir_aprovacao(self):
        _, saida, mensagem = self.rodar("noite", "ok")
        self.assertIn("aprovar_camara=false", saida)
        self.assertIn("PRÉVIA", mensagem)

    def test_dia_sem_sessao_nao_manda_mensagem(self):
        codigo, _, mensagem = self.rodar("manha", "sem_sessao")
        self.assertEqual(codigo, 0)
        self.assertIsNone(mensagem)

    def test_noite_aguardando_nao_incomoda(self):
        _, _, mensagem = self.rodar("noite", "aguardando")
        self.assertIsNone(mensagem)

    def test_manha_aguardando_vira_alerta(self):
        _, _, mensagem = self.rodar("manha", "aguardando")
        self.assertIn("ALERTA", mensagem)

    def test_aviso_que_nao_chega_faz_a_execucao_falhar(self):
        codigo, _, _ = self.rodar("manha", "ok", canais=())
        self.assertEqual(codigo, 1)


class AprovacaoELembretes(PastaTemporaria):
    def test_aprovar_grava_no_historico(self):
        self.gravar_rascunho(rascunho())
        aprovacao.aprovar("camara", dt.date(2026, 12, 8))
        historico = aprovacao.caminho_historico("camara", dt.date(2026, 12, 8))
        self.assertTrue(json.loads(historico.read_text(encoding="utf-8"))["aprovacao"]["aprovado"])

    def test_lembrete_so_para_pendente_ha_mais_de_24h(self):
        agora = dt.datetime.now(BRASILIA)
        velho = (agora - dt.timedelta(hours=30)).isoformat(timespec="seconds")
        self.gravar_rascunho(rascunho("2026-12-04", velho))
        self.gravar_rascunho(rascunho("2026-12-08"))  # recente
        self.gravar_rascunho(rascunho("2026-12-03", velho, aprovado=True))
        self.gravar_rascunho(rascunho("2026-12-02", velho, recusado=True))
        self.assertEqual(rodada.lembretes(agora), ["CÂMARA de 04/12/2026"])

    def test_recusa_anota_o_motivo(self):
        self.gravar_rascunho(rascunho())
        with mock.patch.object(aprovacao, "motivo_da_recusa", return_value=(True, "número errado")):
            texto = aprovacao.registrar_recusa("camara", dt.date(2026, 12, 8))
        self.assertIn("número errado", texto)
        linha = (self.raiz / "dados" / "recusas.jsonl").read_text(encoding="utf-8")
        self.assertIn("número errado", linha)

    def test_falha_tecnica_nao_vira_recusa(self):
        self.gravar_rascunho(rascunho())
        with mock.patch.object(aprovacao, "motivo_da_recusa", return_value=(False, "")):
            texto = aprovacao.registrar_recusa("camara", dt.date(2026, 12, 8))
        self.assertIn("ALERTA", texto)
        self.assertFalse((self.raiz / "dados" / "recusas.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
