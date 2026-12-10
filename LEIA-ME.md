# Vossa Frequência — robô de coleta

Este robô coleta, confere e prepara os dados de presença da Câmara (e, depois, do Senado) para a página @vossafrequencia. Ele roda sozinho no GitHub, sem precisar de computador ligado, e só grava um dia no histórico oficial depois da sua aprovação.

As regras do projeto estão em `../Especificação do robô (para o Claude Code).md`.

## Como é o seu dia

| Horário | O que chega no WhatsApp | O que você faz |
|---|---|---|
| 22h | **PRÉVIA** do dia: números e ausentes | Nada. Serve para você já ir pensando no post. |
| 7h | **PARA APROVAR**: a versão final do dia anterior, com o link | Confere os números e toca em Aprovar ou Recusar (cerca de 5 min) |
| Qualquer hora | **ALERTA**: algo deu errado | Ver "Quando chega um alerta", abaixo |

Por que a aprovação só chega às 7h: a coleta da manhã pega as justificativas que entram tarde e as sessões que passam da meia-noite. Assim chega um único pedido de aprovação por dia.

Dias sem sessão deliberativa (fins de semana, a maioria das segundas e sextas, recesso): não chega mensagem nenhuma.

## Como aprovar ou recusar pelo celular

1. Abra o link que veio na mensagem "PARA APROVAR". Ele abre no app do GitHub ou no navegador, já com a sua conta.
2. Toque em **Review deployments** (revisar).
3. Marque **aprovacao-camara**.
4. Escolha:
   - **Approve and deploy** (aprovar): o dia é gravado no histórico oficial.
   - **Reject** (recusar): nada é gravado. Escreva no campo de comentário o que estava errado (ex.: "Fulano estava em missão oficial"). O motivo fica anotado em `dados/recusas.jsonl` e você recebe a confirmação no WhatsApp.

Se você não responder em 24 horas, a mensagem das 7h do dia seguinte traz um **LEMBRETE**. Nada é publicado por falta de resposta. Depois de 30 dias sem resposta, o GitHub cancela aquele pedido sozinho.

## Como ver se o robô rodou

No GitHub, abra o repositório e vá em **Actions > Coleta diária**. Cada execução tem uma marca:

- verde: deu tudo certo;
- amarelo: está esperando a sua aprovação;
- vermelho: deu erro.

Toque numa execução para ver o resumo do dia, mesmo que o WhatsApp tenha falhado.

O GitHub pode atrasar as execuções agendadas em alguns minutos (às vezes até uma hora). Isso é normal.

## Quando chega um alerta

O alerta diz o motivo em português. Na maioria dos casos (uma fonte fora do ar, por exemplo) não é preciso fazer nada: o robô tenta de novo na próxima coleta. Se o mesmo alerta se repetir, abra o Claude Code e mostre a mensagem.

Se nenhum aviso chegar (o WhatsApp e o e-mail falharam), a execução fica vermelha e o próprio GitHub manda um e-mail para você.

Para refazer um dia à mão: **Actions > Coleta diária > Run workflow**, escolha "manha" e preencha a data (AAAA-MM-DD).

## Como mudar horários, avisos e modo

Quase tudo fica em [config.toml](config.toml). Dá para editar direto no site do GitHub, pelo ícone de lápis.

- **Passar para o modo automático** (o robô grava sem esperar você): troque `modo_aprovacao = "sim"` por `modo_aprovacao = "nao"`. Faça isso só depois de algumas semanas sem nenhum erro. Para voltar, troque para `"sim"` de novo.
- **Mudar o número do WhatsApp ou o e-mail:** em **Settings > Secrets and variables > Actions**, atualize o segredo correspondente (lista abaixo).
- **Mudar os horários:** os horários ficam em `.github/workflows/coleta.yml`, no horário UTC (Brasília + 3 horas). Peça ao Claude Code.

## Instalação (uma vez só)

### 1. Ativar o WhatsApp (CallMeBot, gratuito)

1. Salve o número **+34 644 45 70 57** nos contatos do celular, com qualquer nome (ex.: "Robô Vossa Frequência").
2. Mande para esse contato, pelo WhatsApp, exatamente: `I allow callmebot to send me messages`
3. Em até 2 minutos chega a resposta com a sua **APIKEY** (um número). Guarde esse número. Se não chegar, o CallMeBot pede para tentar de novo só depois de 24 horas.

O CallMeBot só manda mensagens para o seu próprio número e é feito para uso pessoal, que é exatamente o caso aqui. Ele não é oficial da Meta e pode sair do ar: por isso existe o e-mail de reserva.

### 2. E-mail de reserva (recomendado)

1. Na sua conta Google, ative a **verificação em duas etapas** (se ainda não estiver ativa).
2. Crie uma **senha de app** em myaccount.google.com/apppasswords, com o nome "Vossa Frequência". O Google mostra uma senha de 16 letras: guarde.

### 3. Repositório no GitHub

O Claude Code cria o repositório **vossa-frequencia** na sua conta e envia os arquivos. O repositório precisa ser **público**: no plano gratuito, a aprovação obrigatória só funciona em repositórios públicos. Os dados são todos públicos (vêm da Câmara), e o seu número, a chave e a senha ficam nos Secrets, que ninguém vê.

### 4. Segredos (você mesma cadastra)

No repositório, vá em **Settings > Secrets and variables > Actions > New repository secret** e crie:

| Nome | Valor |
|---|---|
| `CALLMEBOT_TELEFONE` | Seu WhatsApp com DDI e DDD, ex.: `+5511999998888` |
| `CALLMEBOT_CHAVE` | A APIKEY do passo 1 |
| `EMAIL_REMETENTE` | O seu Gmail |
| `EMAIL_SENHA_APP` | A senha de app de 16 letras do passo 2 |
| `EMAIL_DESTINO` | Onde quer receber (pode deixar em branco para usar o mesmo Gmail) |

### 5. Aprovação obrigatória

O Claude Code cria o ambiente **aprovacao-camara** com você como revisora obrigatória. Para conferir: **Settings > Environments > aprovacao-camara**, deve aparecer "Required reviewers" com o seu nome.

### 6. Primeiro teste

**Actions > Coleta diária > Run workflow**, momento "manha", data de um dia com sessão (ex.: `2026-12-09`). Em alguns minutos deve chegar a mensagem "PARA APROVAR" no WhatsApp.

## Andamento

| Etapa | O que é | Situação |
|---|---|---|
| 1 | Explorar as APIs da Câmara | Feita em 10/12/2026 ([relatório](docs/etapa-1-apis-da-camara.md)) |
| 2 | Coleta da Câmara para um dia, com as conferências | Feita em 10/12/2026 ([relatório](docs/etapa-2-coleta-da-camara.md)) |
| 3 | Rodar sozinho às 22h e às 7h, avisos no WhatsApp e aprovação pelo celular | Código pronto em 10/12/2026; falta a instalação acima |
| 4 | Histórico desde 1999 | — |
| 5 | Senado | — |
| 6 | Ranking mensal por partido | — |
| 7 | Cards e legendas | — |
| 8 | Ranking por espectro político | — |

## Pastas

- `robo/`: o código do robô.
- `testes/`: 32 testes automáticos (rodam antes de cada coleta) e, em `amostras/`, dados reais das fontes oficiais.
- `dados/rascunho/`: dias coletados e conferidos, esperando a sua aprovação.
- `dados/historico/`: dias aprovados. É o histórico oficial da página.
- `dados/falhas/`: coletas que pararam numa conferência, para investigar.
- `dados/recusas.jsonl`: dias que você recusou, com o motivo.
- `docs/`: relatórios de cada etapa.

## Para o Claude Code

- Rodar um dia: `python -m robo.coletar --data AAAA-MM-DD`. Rodada agendada: `python -m robo.rodada --momento manha|noite [--data ...]`.
- Testes: `python -m unittest discover -s testes`. Só a biblioteca padrão do Python 3.11 ou mais nova.
- Fluxo do GitHub Actions (`.github/workflows/coleta.yml`):
  1. `coletar` grava o rascunho e faz commit.
  2. `aprovar-camara` (ambiente `aprovacao-camara`) grava o dia no histórico.
  3. Se for recusado, `recusa-camara` lê o comentário em `GET /repos/{repo}/actions/runs/{id}/approvals`.
- Os dados brutos das fontes ficam 90 dias como artefato de cada execução, fora do repositório.
- **[confirmar]** O texto exato da resposta de sucesso do CallMeBot. O robô aceita "queued" ou "sent"; conferir no primeiro envio real.
