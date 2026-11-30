# Astelemetria

App de telemetria para o **Assetto Corsa original** (com Custom Shaders Patch). Ele grava as suas voltas, analisa, mostra no celular onde você mandou melhor e, nas próximas fases, vai conversar com você no box como chefe de equipe e ajustar o setup.

| Fase | O que faz | Situação |
|---|---|---|
| 1. Gravar | conta 5 voltas válidas (+3 num botão), avisa BOX, salva um arquivo por sessão | pronta, falta você testar no jogo |
| 2. Analisar | numera as curvas, faz a pré-análise e mostra tudo no celular | pronta, falta você testar no jogo |
| 3. Ajustar | proposta de setup, aplicar no box, voltar o anterior | próxima |
| 4. Conversar | voz + chefe de equipe com IA | depois |

---

## O que você precisa

- Assetto Corsa (Steam) no Windows, com **Custom Shaders Patch (CSP)** ativado no Content Manager.
- **Python 3.10 ou mais novo**, para o servidor da análise e do celular:
  1. Abra [python.org/downloads](https://www.python.org/downloads/) e baixe o Python.
  2. Na **primeira tela** do instalador, **marque "Add python.exe to PATH"**. É fácil esquecer.
  3. Clique em **Install Now** e espere terminar.
- Celular no **mesmo Wi-Fi** do PC.

## Instalar (uma vez)

1. Baixe o código: [clique aqui para baixar o .zip](https://github.com/saque1211/Astelemetria/archive/refs/heads/ccr-6650116f-dte6fc.zip).
2. Clique com o botão direito no arquivo baixado → **Extrair tudo** → escolha uma pasta fácil (por exemplo `Documentos\Astelemetria-codigo`).
3. **Feche o Assetto Corsa** se estiver aberto.
4. Dentro da pasta extraída, dê **dois cliques em `instalar.bat`**.
   - Se aparecer "O Windows protegeu o computador", clique em **Mais informações** → **Executar assim mesmo**.
   - Se ele não achar a pasta do jogo, ele pede: na Steam, botão direito no Assetto Corsa → **Gerenciar** → **Ver arquivos locais**, copie o endereço da pasta e cole na janela preta.
5. Quando aparecer **Pronto!**, o app do jogo está instalado. Ele também cria **`lua-sdk.zip` na Área de Trabalho**: é a documentação do CSP que eu preciso conferir. Mande esse arquivo para mim.

Para atualizar depois: baixe e extraia de novo. O `iniciar.bat` atualiza o app do jogo sozinho (com o jogo fechado). Suas sessões e configurações não são apagadas.

## Toda vez que for treinar

1. Dê **dois cliques em `iniciar.bat`** e deixe a janela preta aberta.
   - Na primeira vez ele prepara o Python (leva um minuto).
   - O Windows pode perguntar sobre o **Firewall**: deixe marcado **Redes privadas** e clique em **Permitir acesso**. Sem isso o celular não conecta.
   - Abre uma página no PC com um **QR code**.
2. **No celular**, aponte a câmera para o QR code e abra o link. Dica: adicione à tela inicial para abrir rápido da próxima vez.
3. Abra o jogo pelo Content Manager normalmente.

## Testar as Fases 1 e 2 no jogo

**Fase 1 está certa quando:** você dá 5 voltas, o contador chega em 5/5 e o arquivo aparece.
**Fase 2 está certa quando:** o celular mostra o mapa e a pré-análise bate com o que você sentiu.

1. Ligue o `iniciar.bat` e abra o link no celular (veja acima).
2. No Content Manager escolha um carro e uma pista (sugestão: Mazda MX-5 Cup em Magione), modo **Practice**, e entre no jogo.
3. Ainda no box, leve o mouse até o **canto direito da tela**: aparece a barra de apps. Clique em **Astelemetria** (o contador) e em **Astelemetria Config**. Arraste as janelas para onde quiser; o jogo lembra da posição.
4. Na janela **Astelemetria Config**:
   - clique no campo embaixo de "Botão que soma +3 voltas" e **aperte o botão do volante** que você quer usar;
   - confira se aparece o **endereço do celular**. Se aparecer "Servidor do PC: desligado", o `iniciar.bat` não está rodando.
5. Saia do box. A janela mostra **● gravando - stint 1** e **0/5**. No celular, o selo lá em cima vira **GRAVANDO 0/5**.
6. Dê voltas normais. A **volta de saída do box não conta**; dependendo da pista, aparecem 1 ou 2 avisos "Não contou: saída do box". Depois disso, cada volta limpa sobe o contador.
7. (Opcional) Corte uma curva com as 4 rodas fora: aparece "Não contou: cortou a pista".
8. Em **5/5** aparece **BOX BOX** na janela e uma mensagem na tela do jogo. Aperte o botão do volante: "**meta agora 8**".
9. Volte e **pare no box**. Aí:
   - a janela do jogo mostra a **PRÉ-ANÁLISE** (melhor volta e problemas que se repetiram);
   - o arquivo da sessão aparece em `Documentos\Assetto Corsa\Astelemetria\sessoes\`.
10. No celular, olhe as abas embaixo:
    - **Pré:** a pré-análise do stint, com os problemas que se repetiram em 3 voltas ou mais.
    - **Mapa:** a pista com as curvas numeradas (C1, C2…). **Toque numa curva** para ver onde você mandou melhor: ponto de freada, velocidade mínima, marcha, velocidade de saída e a volta. O ponto laranja no mapa é a sua melhor freada.
    - **Voltas:** todos os tempos, a melhor em roxo, e por que cada volta não contou.
    - **Setup:** o setup de cada stint, o que mudou de um para o outro e o histórico com o mesmo carro e pista.
    - **Sessões:** sessões antigas e o botão **Salvar esta sessão** (dá um nome para achar depois).

### Depois do teste, me mande

- Se o contador chegou em 5/5, se o arquivo apareceu e se a pré-análise bateu com o que você sentiu no carro (onde saiu de frente, de traseira, travou roda).
- Prints da janela do jogo e do celular.
- Os logs: `Documentos\Assetto Corsa\Astelemetria\logs\astelemetria_lua.log` e `servidor.log`.
- O `.zip` da sessão e o `lua-sdk.zip` da Área de Trabalho.
- Se o **mapa apareceu espelhado** (curvas para o lado errado), me avise. Ainda não confirmei como o jogo orienta os eixos.

## Como a análise funciona

**Curvas:** curva é onde o carro puxa força G lateral de verdade. Assim as curvas rápidas também entram. Na primeira sessão com 2 voltas válidas numa pista, a numeração é gravada (`pistas\<pista>.json`), e a C3 vai ser sempre a mesma C3 naquela pista. Se a primeira numeração ficou ruim, no celular tem o botão **Refazer numeração das curvas com esta sessão**.

**Cada curva tem trechos:** freada, entrada, meio (em volta do ponto mais lento) e saída.

**O que é procurado em cada trecho:**
| Vício | Como aparece nos dados |
|---|---|
| Saindo de frente | as rodas da frente escorregam bem mais que as de trás (1,4×) |
| Traseira escapando | as de trás escorregam bem mais que as da frente (1,3×) |
| Roda travando | na freada, a roda gira bem mais devagar que o carro anda |
| Roda patinando | acelerando na saída, a roda gira bem mais rápido que o carro anda |

**Regra do setup:** só vira problema se o mesmo vício aparecer na mesma curva em **pelo menos 3 voltas válidas** do mesmo stint. Menos que isso aparece como "sinal isolado". Rodada, batida e corte aparecem como "isolado, não é setup".

**Onde mandei melhor:** em cada curva, a volta com o menor tempo de um ponto fixo antes da freada até a saída da curva. Não é a maior velocidade, é quem fez o trecho inteiro mais rápido.

Todos esses limites ficam em `config\astelemetria.ini`, na seção `[ANALISE]`, para a gente calibrar com os seus dados.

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

Toda volta fica gravada mesmo quando não conta, com o motivo e onde aconteceu.

## Onde ficam as coisas

Tudo em `Documentos\Assetto Corsa\Astelemetria\`:

| Pasta / arquivo | O que é |
|---|---|
| `sessoes\*.zip` | **um arquivo por sessão**: `sessao.json` (carro, pista, setup, stints, voltas) e `voltas\volta_001.csv`… (~60 linhas por segundo) |
| `sessoes\_parcial\` | voltas soltas da sessão em andamento; o app limpa sozinho |
| `pistas\*.json` | a numeração das curvas de cada pista |
| `salvas.json` e `analises\` | sessões que você salvou pelo celular |
| `config\astelemetria.ini` | limites de detecção, meta de voltas e porta do servidor (abra com o Bloco de Notas) |
| `config\link_celular.txt` | o código secreto do link do celular; apague para gerar outro |
| `logs\` | `astelemetria_lua.log` (jogo) e `servidor.log` (PC) |

Para mudar um limite: edite `config\astelemetria.ini` e salve. O servidor usa na hora; o app do jogo só lê quando o jogo abre.

## Problemas comuns

- **O celular não abre o link:**
  - confira se o celular está no mesmo Wi-Fi;
  - no Windows, a rede precisa estar como **Privada**: Configurações → Rede e Internet → Wi-Fi (ou Ethernet) → Tipo de perfil de rede: Privado;
  - confira se o Firewall liberou o Python;
  - a página do QR mostra outros endereços do PC para tentar.
- **"Link inválido" no celular:** abra de novo pelo QR code (o código secreto pode ter mudado).
- **A janela do jogo diz "Servidor do PC desligado":** dê dois cliques no `iniciar.bat` e deixe a janela aberta.
- **"NÃO ACHEI O PYTHON":** instale o Python marcando "Add python.exe to PATH" (veja acima).
- **O app não aparece na barra do jogo:** confira no Content Manager → Settings → Custom Shaders Patch se o CSP está ativo. Rode o `instalar.bat` de novo e me mande `logs\instalar.log` (fica na pasta do código).

## Para quem programa

- `app/Astelemetria/`: app Lua do CSP (vai para `assettocorsa\apps\lua\Astelemetria`).
- `servidor/astelemetria/`: servidor Python, só biblioteca padrão mais `segno` para o QR code. Rodar: `PYTHONPATH=servidor python -m astelemetria`.
- `ferramentas/`: instalador e `verificar_sessao.py`.
- `testes/`: `pip install lupa segno` e `python -m unittest discover -s testes -v`. Os testes rodam o app Lua de verdade num CSP de mentira e geram pistas sintéticas com vícios plantados.
- `CLAUDE.md`: decisões e o que já foi feito.
