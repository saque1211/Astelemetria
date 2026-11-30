# Astelemetria

App de telemetria para o **Assetto Corsa original** (com Custom Shaders Patch). Ele grava as suas voltas, depois vai analisar, conversar com você no box como chefe de equipe e ajustar o setup.

**Fase atual: 1 — Gravar.** O app no jogo grava a telemetria, conta as voltas válidas (meta de 5, +3 num botão), avisa quando voltar pro box e salva um arquivo por sessão.

---

## O que você precisa

- Assetto Corsa (Steam) no Windows.
- Content Manager com o **Custom Shaders Patch (CSP)** ativado. O instalador confere isso.
- Nada mais por enquanto. Python só entra na Fase 2 (e para a ferramenta opcional de conferir o arquivo).

## Instalar (uma vez)

1. Baixe o código: [clique aqui para baixar o .zip](https://github.com/saque1211/Astelemetria/archive/refs/heads/ccr-6650116f-dte6fc.zip).
2. Clique com o botão direito no arquivo baixado → **Extrair tudo** → escolha uma pasta fácil (por exemplo `Documentos\Astelemetria-codigo`).
3. **Feche o Assetto Corsa** se estiver aberto.
4. Dentro da pasta extraída, dê **dois cliques em `instalar.bat`**.
   - Se aparecer "O Windows protegeu o computador", clique em **Mais informações** → **Executar assim mesmo**.
   - Se ele não achar a pasta do jogo, ele pede: na Steam, botão direito no Assetto Corsa → **Gerenciar** → **Ver arquivos locais**, copie o endereço da pasta e cole na janela preta.
5. Quando aparecer **Pronto!**, o app está instalado. Ele também cria o arquivo **`lua-sdk.zip` na sua Área de Trabalho**: é a documentação do CSP que eu preciso conferir. Mande esse arquivo para mim.

Para atualizar depois: baixe de novo, extraia e rode o `instalar.bat` de novo. Suas sessões e configurações não são apagadas.

## Testar a Fase 1 no jogo

O teste está certo quando: **você dá 5 voltas, o contador chega em 5/5 e o arquivo aparece.**

1. No Content Manager escolha um carro e uma pista (sugestão: Mazda MX-5 Cup em Magione), modo **Practice**, e entre no jogo.
2. Ainda no box, leve o mouse até o **canto direito da tela**: aparece a barra de apps. Clique em **Astelemetria** (o contador) e em **Astelemetria Config**. Arraste as janelas para onde quiser; o jogo lembra da posição.
3. Na janela **Astelemetria Config**, clique no campo embaixo de "Botão que soma +3 voltas" e **aperte o botão do volante** que você quer usar (ou uma tecla). Depois pode fechar essa janela.
4. Saia do box. A janela mostra **● gravando - stint 1** e **0/5**.
5. Dê voltas normais. A **volta de saída do box não conta** (dependendo da pista, aparecem 1 ou 2 avisos "Não contou: saída do box" antes de começar a contar; é normal). Depois disso, cada volta limpa sobe o contador e aparece "Volta válida" com o tempo.
6. (Opcional) Teste uma volta que não conta: corte uma curva com as 4 rodas fora. Ao cruzar a linha aparece "Não contou: cortou a pista". Rodada e batida também aparecem.
7. Em **5/5** aparece **BOX BOX** na janela e também uma mensagem na tela do jogo.
8. Aperte o botão do volante que você escolheu: aparece "**+3 voltas: meta agora 8**". O contador vira 5/8.
9. Volte e **pare no box**. O arquivo da sessão aparece em
   `Documentos\Assetto Corsa\Astelemetria\sessoes\` com um nome assim: `2026-11-30_15-30-00_ks_mazda_mx5_cup_magione.zip`.

O `.zip` também é atualizado a cada 3 voltas. Se o jogo fechar ou travar antes, ele é montado na próxima vez que você abrir o jogo.

### Depois do teste, me mande

- Se o contador chegou em 5/5 e se o arquivo apareceu (um print da janela ajuda).
- O log: `Documentos\Assetto Corsa\Astelemetria\logs\astelemetria_lua.log`.
- O `.zip` da sessão.
- O `lua-sdk.zip` da Área de Trabalho, se ainda não mandou.

### Conferir o arquivo sem abrir o jogo (opcional, precisa de Python)

Se tiver Python instalado ([python.org](https://www.python.org/downloads/), marque "Add python.exe to PATH" na instalação), dê dois cliques em `ferramentas\verificar_sessao.bat`. Ele mostra a sessão mais recente: cada volta, o tempo, se contou e por quê, e quantas amostras por segundo foram gravadas. Também dá para arrastar um `.zip` em cima do `.bat`.

## Que voltas contam

A volta **não conta** quando:

| Motivo | Como o app percebe |
|---|---|
| Saída do box | a volta começou no pit lane |
| Entrada no box | a volta passou pelo pit lane depois de andar na pista |
| AC invalidou | o próprio Assetto Corsa marcou a volta como inválida |
| Cortou a pista | mais de 2 rodas fora da pista por pelo menos 0,1 s |
| Rodada | carro mais de 75° de lado acima de 30 km/h por 0,15 s |
| Batida | contato com algo acima de 25 km/h |
| Incompleta | o app não viu a volta inteira (abriu no meio, reset, teleporte para o box) |

Toda volta fica gravada mesmo quando não conta, com o motivo e onde aconteceu, para a análise da Fase 2.

Gravação: só com o carro fora do box. Com o jogo pausado não grava, e replay não é gravado.

## Onde ficam as coisas

Tudo em `Documentos\Assetto Corsa\Astelemetria\`:

| Pasta / arquivo | O que é |
|---|---|
| `sessoes\*.zip` | **um arquivo por sessão**: dentro, `sessao.json` (carro, pista, setup, stints, voltas e motivos) e `voltas\volta_001.csv`... (telemetria, ~60 linhas por segundo) |
| `sessoes\_parcial\` | voltas soltas da sessão em andamento; o app limpa sozinho depois |
| `config\astelemetria.ini` | os limites de detecção e a meta de voltas (abra com o Bloco de Notas) |
| `logs\astelemetria_lua.log` | erros e avisos, para copiar e me mandar |

Para mudar um limite: edite `config\astelemetria.ini`, salve e reinicie a sessão no jogo. Se apagar o arquivo, o app cria de novo com os valores padrão.

## Problemas comuns

- **O app não aparece na barra da direita:** confira no Content Manager → Settings → Custom Shaders Patch se o CSP está ativo. Rode o `instalar.bat` de novo e me mande `logs\instalar.log` (fica na pasta do código).
- **A janela mostra ERRO:** o texto diz o que falta (geralmente CSP velho). Me mande o log.
- **O contador não sobe:** a janela mostra o motivo da última volta. Se achar que está errado, me mande o log e o `.zip`.

## Para quem programa

- `app/Astelemetria/`: o app Lua do CSP (copiado para `assettocorsa\apps\lua\Astelemetria`).
- `ferramentas/`: instalador e conferência do arquivo da sessão.
- `testes/`: rodam o app de verdade num CSP de mentira (LuaJIT). `pip install lupa` e `python -m unittest discover -s testes -v`.
- `CLAUDE.md`: decisões e o que já foi feito.
