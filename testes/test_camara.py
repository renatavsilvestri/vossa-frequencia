"""Testes com a lista de presença real de 08/12/2026.

Rodar:  python -m unittest discover -s testes
"""

import copy
import datetime as dt
import unittest
from pathlib import Path

from robo import camara, conferencia, resumo

AMOSTRA = Path(__file__).parent / "amostras" / "camara-presencas-2026-12-08.xml"
DATA = dt.date(2026, 12, 8)
ID_SESSAO = 85671


def montar_amostra():
    """Rascunho do dia 08/12 com uma API nova que concorda com a fonte principal."""
    presencas = camara.ler_presencas_dia(AMOSTRA.read_bytes())
    sessoes = [{"id": ID_SESSAO, "tipo": "Sessão Deliberativa", "inicio": "2026-12-08T14:42",
                "fim": "2026-12-08T22:03", "situacao": "Encerrada",
                "link": camara.link_evento(ID_SESSAO)}]
    presentes = {ID_SESSAO: [{"id": 100000 + p["matricula"], "nome": p["nome"],
                              "partido": p["partido"], "uf": p["uf"]}
                             for p in presencas["parlamentares"]
                             if p["frequencia_dia"] == "Presença"]}
    return presencas, sessoes, presentes


def rascunho_amostra():
    presencas, sessoes, presentes = montar_amostra()
    return camara.montar_rascunho(DATA, presencas, sessoes, presentes, {})


class LeituraDaCamara(unittest.TestCase):
    def test_totais_batem_com_a_etapa_1(self):
        r = rascunho_amostra()
        self.assertEqual(r["totais"], {"em_exercicio": 512, "presentes": 500,
                                       "falta_justificada": 7, "falta_sem_justificativa": 5})

    def test_nome_sem_partido_e_partido_sem_espacos(self):
        presencas = camara.ler_presencas_dia(AMOSTRA.read_bytes())
        primeiro = presencas["parlamentares"][0]
        self.assertEqual(primeiro["nome"], "Acácio Favacho")
        self.assertEqual(primeiro["partido"], "MDB")
        self.assertEqual(primeiro["uf"], "AP")

    def test_justificativas_ficam_guardadas(self):
        r = rascunho_amostra()
        justificadas = [p for p in r["parlamentares"] if p["situacao"] == "falta_justificada"]
        self.assertTrue(all(p["justificativa"] for p in justificadas))

    def test_sessao_ligada_pela_lista_de_presentes(self):
        r = rascunho_amostra()
        self.assertEqual(r["sessoes"][0]["id_evento"], ID_SESSAO)
        self.assertEqual(r["sessoes"][0]["presentes_na_conferencia"], 500)

    def test_partido_cortado_pela_camara_e_corrigido(self):
        partidos = {p["partido"] for p in rascunho_amostra()["parlamentares"]}
        self.assertIn("Republicanos", partidos)
        self.assertIn("Solidariedade", partidos)
        self.assertNotIn("Republican", partidos)

    def test_terca_nao_tem_aviso_de_aplicativo(self):
        self.assertFalse(rascunho_amostra()["presenca_pelo_aplicativo_possivel"])

    def test_filtra_so_deliberativas_do_plenario(self):
        paginas = [{"dados": [
            {"id": 1, "descricaoTipo": "Sessão Não Deliberativa Solene", "situacao": "Encerrada",
             "dataHoraInicio": "2026-12-08T09:00", "orgaos": [{"sigla": "PLEN"}]},
            {"id": 2, "descricaoTipo": "Sessão Deliberativa", "situacao": "Encerrada",
             "dataHoraInicio": "2026-12-08T14:42", "orgaos": [{"sigla": "PLEN"}]},
            {"id": 3, "descricaoTipo": "Reunião Deliberativa", "situacao": "Encerrada",
             "dataHoraInicio": "2026-12-08T10:00", "orgaos": [{"sigla": "CCJC"}]},
            {"id": 4, "descricaoTipo": "Sessão Deliberativa", "situacao": "Cancelada",
             "dataHoraInicio": "2026-12-08T18:00", "orgaos": [{"sigla": "PLEN"}]},
        ]}]
        self.assertEqual([s["id"] for s in camara.ler_sessoes_deliberativas(paginas)], [2])


class Conferencias(unittest.TestCase):
    def test_dia_correto_passa_em_tudo(self):
        checagens = conferencia.conferir(rascunho_amostra())
        self.assertTrue(all(c.ok for c in checagens), [c for c in checagens if not c.ok])

    def test_fontes_discordando_para_o_robo(self):
        presencas, sessoes, presentes = montar_amostra()
        presentes[ID_SESSAO].pop()  # a API nova "perde" um presente
        r = camara.montar_rascunho(DATA, presencas, sessoes, presentes, {})
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("As duas fontes da Câmara concordam", falhas)

    def test_nome_repetido_para_o_robo(self):
        r = rascunho_amostra()
        r["parlamentares"].append(copy.deepcopy(r["parlamentares"][0]))
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("Ninguém aparece duas vezes", falhas)

    def test_partido_cortado_desconhecido_para_o_robo(self):
        r = rascunho_amostra()
        r["parlamentares"][0]["partido"] = "Democracia"  # 10 letras: pode estar cortado
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("Partidos com nome completo", falhas)

    def test_situacao_desconhecida_para_o_robo(self):
        r = rascunho_amostra()
        r["parlamentares"][0]["situacao"] = "desconhecida: Licença"
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("Situações conhecidas", falhas)

    def test_poucos_deputados_em_exercicio_para_o_robo(self):
        r = rascunho_amostra()
        del r["parlamentares"][100:]
        r["totais"] = {"em_exercicio": 100, "presentes": 100,
                       "falta_justificada": 0, "falta_sem_justificativa": 0}
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("Presentes + ausentes = em exercício", falhas)

    def test_sessao_a_mais_na_api_nova_para_o_robo(self):
        presencas, sessoes, presentes = montar_amostra()
        sessoes.append({"id": 99, "tipo": "Sessão Deliberativa", "inicio": "2026-12-08T23:00",
                        "fim": None, "situacao": "Encerrada", "link": camara.link_evento(99)})
        r = camara.montar_rascunho(DATA, presencas, sessoes, presentes, {})
        falhas = [c.nome for c in conferencia.conferir(r) if not c.ok]
        self.assertIn("Sessões com tipo e horário", falhas)

    def test_poucas_mudancas_desde_a_coleta_anterior_passam(self):
        anterior, atual = rascunho_amostra(), rascunho_amostra()
        ausente = next(p for p in atual["parlamentares"] if p["situacao"] == "falta_sem_justificativa")
        ausente["situacao"] = "falta_justificada"  # justificativa que chegou de madrugada
        mudancas = conferencia.comparar(anterior, atual)
        self.assertEqual(len(mudancas), 1)
        self.assertTrue(conferencia.mudancas_aceitaveis(mudancas, conferencia.LIMITES_PADRAO).ok)

    def test_muitas_mudancas_desde_a_coleta_anterior_param_o_robo(self):
        anterior, atual = rascunho_amostra(), rascunho_amostra()
        for p in atual["parlamentares"][:40]:
            p["situacao"] = "falta_sem_justificativa"
        checagens = conferencia.conferir(atual, anterior)
        self.assertFalse(checagens[-1].ok)


class Resumo(unittest.TestCase):
    def test_resumo_traz_numeros_e_nomes_no_formato_da_cartilha(self):
        r = rascunho_amostra()
        r["conferencias"] = [c.como_dict() for c in conferencia.conferir(r)]
        texto = resumo.texto_resumo(r)
        self.assertIn("CÂMARA · terça-feira, 08/12/2026", texto)
        self.assertIn("Presentes: 500", texto)
        self.assertIn("Sem justificativa (5):", texto)
        self.assertIn("Justificativa enviada (7):", texto)
        self.assertIn("Adolfo Viana (PSDB-BA)", texto)
        self.assertIn("Jorge Braz (Republicanos-RJ)", texto)
        self.assertIn("Conferências: 7 de 7 passaram.", texto)

    def test_motivo_da_justificativa_nao_aparece_no_resumo(self):
        r = rascunho_amostra()
        r["conferencias"] = []
        self.assertNotIn("Missão Autorizada", resumo.texto_resumo(r))


if __name__ == "__main__":
    unittest.main()
