# Etapa 2 — Coleta da Câmara para um dia

Concluída em 10/12/2026. O robô já busca a presença de qualquer dia nas fontes oficiais, confere tudo e monta o resumo que vai chegar no seu celular.

## O que o robô faz

1. Busca as sessões do dia na API nova e a lista de presença no webservice antigo.
2. Decide a situação do dia:

   | Situação | Quando | O que acontece |
   |---|---|---|
   | ok | Sessão terminou e todas as conferências passaram | Grava o rascunho e prepara o resumo para aprovação |
   | sem sessão | Não houve sessão deliberativa | Só avisa "nada a aprovar" |
   | aguardando | A sessão não terminou ou a lista ainda não saiu | Tenta de novo na próxima coleta |
   | falhou | Uma conferência falhou ou a fonte não respondeu | Não grava rascunho, guarda os dados brutos e manda alerta com o motivo |

3. Faz as conferências. Se uma falhar, o robô para.

## As 8 conferências

| Conferência | O que verifica |
|---|---|
| Situações conhecidas | Todos estão como presente, falta justificada ou falta sem justificativa |
| Presentes + ausentes = em exercício | A soma bate e o número de deputados em exercício está entre 490 e 513 |
| Ninguém aparece duas vezes | Sem nome ou matrícula repetidos |
| Partidos com nome completo | Nenhum partido cortado pela Câmara (ver abaixo) |
| Sessões com tipo e horário | O número de sessões é o mesmo nas duas fontes e todas têm tipo e horário |
| As duas fontes concordam | Os presentes de cada sessão são os mesmos, nome a nome, nas duas fontes |
| Presença do dia coerente | Quem está como presente foi a pelo menos uma sessão |
| Comparação com a coleta anterior | Na segunda coleta do mesmo dia (7h), no máximo 15 mudanças. As mudanças aparecem no resumo |

## Testes com dias reais

| Dia | Tipo de dia | Resultado |
|---|---|---|
| 08/12/2026 | Terça, 1 sessão | ok · 500 presentes, 7 justificadas, 5 sem justificativa |
| 08/12/2026 (de novo) | Segunda coleta do mesmo dia | ok · 8 de 8 conferências, nada mudou |
| 09/12/2026 | Quarta, sessão até depois da meia-noite | ok · 507 presentes |
| 04/12/2026 | Sexta | ok · com o aviso "presença pode ser registrada pelo aplicativo" |
| 06/12/2026 | Domingo | sem sessão |
| 10/06/2015 | 3 sessões no mesmo dia | ok · 476 presentes no dia (346, 470 e 471 por sessão) |
| 10/12/2026 | Hoje, sessão em andamento | aguardando |

Além disso, há 18 testes automáticos que simulam erros (fontes discordando, nome repetido, partido cortado, mudanças demais) e confirmam que o robô para em cada um.

## Descoberta nova: partido cortado

O webservice antigo corta o nome do partido em 10 letras: "Republican" em vez de "Republicanos" e "Solidaried" em vez de "Solidariedade". O robô corrige esses dois. Se aparecer outro partido com 10 letras ou mais, a conferência "Partidos com nome completo" para o robô e manda alerta, para nunca sair um nome cortado num post.

## Exemplo do resumo (08/12/2026)

```
CÂMARA · terça-feira, 08/12/2026

Sessão Deliberativa, 14h42 às 22h03: 500 presentes

Em exercício: 512
Presentes: 500
Faltas com justificativa enviada: 7
Faltas sem justificativa: 5

Sem justificativa (5):
- Adolfo Viana (PSDB-BA)
- Carlos Chiodini (MDB-SC)
- Carlos Sampaio (PSD-SP)
- Delegada Adriana Accorsi (PT-GO)
- Vitor Lippi (PSD-SP)

Justificativa enviada (7):
- Delegada Ione (PL-MG)
- Dorinaldo Malafaia (PDT-AP)
- Dr. Zacharias Calil (MDB-GO)
- Jorge Braz (Republicanos-RJ)
- Maria do Rosário (PT-RS)
- Sóstenes Cavalcante (PL-RJ)
- Valmir Assunção (PT-BA)

Conferências: 7 de 7 passaram.

Fonte oficial:
- https://www.camara.leg.br/evento-legislativo/85671
```

O motivo da justificativa fica guardado no rascunho, mas não aparece no resumo nem vai para os posts.

## Pontos para as próximas etapas

- **Tamanho do histórico (etapa 4):** cada dia ocupa cerca de 115 KB. Com cerca de 3.500 dias de sessão desde 1999, seriam uns 400 MB, grande demais para o GitHub. Na etapa 4 o formato vai ser compactado (por exemplo, SQLite ou CSV).
- **Dados brutos:** ficam fora do repositório (`.gitignore`). Na etapa 3 passam a ser guardados em cada execução do GitHub Actions.
- **A sessão de 09/12 terminou à 0h18.** A coleta das 22h ficaria em "aguardando" nesse dia, e a das 7h fecharia. Isso confirma que a coleta das 7h é necessária.

## Detalhes técnicos (para o Claude Code)

- Sem dependências externas: só a biblioteca padrão do Python 3.11 ou mais nova (`tomllib`, `urllib`, `xml.etree`).
- Rodar um dia: `python -m robo.coletar --data AAAA-MM-DD` (`--sem-salvar` só mostra). Código de saída 1 quando falha.
- Testes: `python -m unittest discover -s testes`.
- Arquivos:
  - `robo/rede.py`: download com 4 tentativas (espera de 3 s, 10 s e 30 s).
  - `robo/camara.py`: endereços, leitura das fontes, ligação das sessões pelo conjunto de presentes e montagem do rascunho.
  - `robo/conferencia.py`: as 8 checagens e a comparação com a coleta anterior.
  - `robo/resumo.py`: textos de resumo, alerta, sem sessão e aguardando.
  - `robo/coletar.py`: junta tudo e grava os arquivos.
- Saídas:
  - `dados/rascunho/camara/AAAA/AAAA-MM-DD.json`: rascunho que passou nas conferências, com `aprovacao.aprovado = false`.
  - `dados/falhas/camara/`: tentativas que falharam.
  - `dados/bruto/`: respostas originais das fontes.
  - `saida/`: texto do aviso.
