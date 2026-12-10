# Etapa 1 — Exploração das APIs da Câmara

Testes feitos em 10/12/2026 com as sessões de 08/12, 09/12 e 04/12/2026, e com dias de 1999 a 2015 para o histórico.

## Resumo em uma frase

A Câmara tem uma fonte oficial que entrega **tudo o que a página precisa**: quem esteve presente, quem faltou e se a falta foi justificada, desde **fevereiro de 1999**. O robô vai usar essa fonte como principal e a API nova só como conferência.

## Os três pontos "[confirmar]" da especificação

| Ponto em aberto | Resposta |
|---|---|
| Qual endpoint traz a presença | **`ListarPresencasDia`** (webservice antigo). Para cada deputado em exercício ele traz: presença, ausência ou ausência justificada, o tipo de justificativa e a situação em cada sessão do dia. |
| Ele traz as justificativas? | **Sim.** Tipos vistos: "Missão Autorizada", "Licença para Tratamento de Saúde" e "Decisão da Mesa". A API nova (`/eventos/{id}/deputados`) **não traz**: ela só lista quem estava presente. |
| Até onde vai o histórico | **24/02/1999** (primeiro dia com dados). Antes disso o serviço volta vazio. A API nova só tem listas confiáveis a partir de 2003; em 1999 e 2001 ela mostra 7 ou 8 deputados por sessão, o que está errado. |

## As duas fontes lado a lado

| | Webservice antigo (`ListarPresencasDia`) | API nova (`/eventos/{id}/deputados`) |
|---|---|---|
| O que lista | Todos os deputados em exercício, com a situação de cada um | Só os presentes |
| Faltas justificadas | Sim, separadas e com o tipo | Não |
| Total de deputados no dia | Sim (512 ou 513), serve de base para a conferência | Não |
| Situação por sessão, quando há mais de uma no dia | Sim | Sim, uma lista por sessão |
| Histórico confiável | Desde 24/02/1999 | Desde cerca de 2003 |
| Formato | XML | JSON |
| Papel no robô | **Fonte principal** | **Conferência** (segunda opinião) |

## Conferência entre as duas fontes

As duas fontes concordaram em todos os testes:

| Sessão | Presentes (webservice antigo) | Presentes (API nova) | Mesmos nomes? |
|---|---|---|---|
| 08/12/2026 | 500 | 500 | Sim, 500 de 500 |
| 09/12/2026 | 507 | 507 | Sim |
| 10/06/2015 (3 sessões) | 346, 470 e 471 | 346, 470 e 471 | — |

Isso vira uma checagem automática: se as duas fontes discordarem, o robô para e manda alerta.

## Números dos dias testados

| Dia | Em exercício | Presentes | Ausência justificada | Ausência sem justificativa |
|---|---|---|---|---|
| 04/12/2026 (sexta) | 513 | 493 | 15 | 5 |
| 08/12/2026 (terça) | 512 | 500 | 7 | 5 |
| 09/12/2026 (quarta) | 512 | 507 | 4 | 1 |

## Descobertas que mudam regras do robô

1. **Presença é contada por dia, não por sessão.** Em 10/06/2015 houve 3 sessões. Um deputado faltou à primeira e foi às outras duas, e a Câmara marcou "Presença" no dia. A justificativa também é registrada para o dia inteiro.
   - **Recomendação:** o post diário usa a situação do dia, que é a contagem oficial da Câmara. O histórico guarda também a situação em cada sessão, para uso futuro.
2. **Sessões solenes não têm lista de presença.** Na API nova elas voltam vazias, e o webservice antigo nem as inclui. Isso confirma a regra de só contar as sessões deliberativas.
3. **O total vem da própria fonte.** O webservice antigo lista todos os deputados em exercício no dia (512 ou 513). Então a checagem "presentes + ausentes = em exercício" usa esse total, sem precisar descontar afastados à mão.
4. **O registro pelo aplicativo não aparece nos dados.** O campo `presencaExterna` estava zerado para todos, inclusive na sexta-feira 04/12, dia em que a presença pode ser registrada pelo Infoleg. Por isso o aviso "presença pode ser registrada pelo aplicativo" continua sendo decidido pelo dia da semana (segunda e sexta), como já diz a especificação.
5. **Os horários das duas fontes não batem.** O webservice antigo diz que a sessão de 08/12 começou às 11h55; a API nova diz 14h42. Por isso as sessões das duas fontes são ligadas pela data e pela ordem, não pelo horário.
6. **O serviço antigo às vezes falha.** Uma consulta de 1999 deu erro e funcionou na segunda tentativa. O robô precisa tentar de novo algumas vezes antes de dar alerta.
7. **Ligação entre os códigos.** O número `carteiraParlamentar` do webservice antigo é a `matricula` do serviço `ObterDeputados`, que leva ao código do deputado na API nova (`ideCadastro`). Bateu nos 512 deputados atuais. Para deputados antigos, a ligação será feita pelo nome, partido e UF da data.

## Pontos que continuam em aberto

- **Justificativas que chegam tarde:** não dá para testar num dia só. A coleta das 7h vai comparar com a das 22h e registrar o que mudou. Em algumas semanas teremos a resposta.
- **Partido na data da sessão:** o webservice antigo já traz o partido de cada deputado no dia consultado. Falta conferir num caso real de troca de partido (etapa 4, histórico).

## Detalhes técnicos (para o Claude Code)

- Presença do dia: `https://www.camara.leg.br/SitCamaraWS/sessoesreunioes.asmx/ListarPresencasDia?data=DD/MM/AAAA&numLegislatura=&numMatriculaParlamentar=&siglaPartido=&siglaUF=`
  - Os parâmetros vazios são obrigatórios. Resposta em XML UTF-8.
  - Campos: `dia/qtdeSessoesDia`, `parlamentar/carteiraParlamentar`, `nomeParlamentar` ("Nome-PARTIDO/UF"), `siglaPartido` (com espaços no fim: aplicar `strip`), `siglaUF`, `descricaoFrequenciaDia` ("Presença" | "Ausência" | "Ausência justificada"), `justificativa`, `presencaExterna`, `sessoesDia/sessaoDia/{inicio, descricao, frequencia}`.
  - Dia sem sessão: `qtdeSessoesDia` vazio e nenhum parlamentar.
- Sessões do dia (API nova): `https://dadosabertos.camara.leg.br/api/v2/eventos?dataInicio=AAAA-MM-DD&dataFim=AAAA-MM-DD&itens=100`. Filtrar os eventos com órgão `PLEN` e `descricaoTipo` = "Sessão Deliberativa". Usar `Accept: application/json`. Não mandar parâmetros vazios na API nova, porque isso dá erro 500.
- Presentes por sessão (API nova): `/api/v2/eventos/{id}/deputados`. Não é paginada: lista tudo numa resposta (já vieram 507 itens).
- Ligação de códigos: `https://www.camara.leg.br/SitCamaraWS/Deputados.asmx/ObterDeputados` (`matricula` → `ideCadastro`).
- Amostra real para os testes automáticos: `testes/amostras/camara-presencas-2026-12-08.xml`.
