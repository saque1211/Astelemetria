# CLAUDE.md — Astelemetria

App de telemetria para Assetto Corsa original + CSP, para um usuário que **não é programador**: explicar tudo em português simples, passo a passo. A especificação completa é o SPEC.md que o usuário mandou (resumo das fases abaixo). Fases uma por vez: só avançar quando o usuário testar no jogo e disser que funcionou.

## Ambiente do usuário
- Windows, Assetto Corsa original (Steam), **CSP via Content Manager** (confirmado), RTX 4060 8 GB, volante Moza R3.
- Nada do app pode pesar no jogo.

## Fases
| Fase | Status | Pronto quando |
|---|---|---|
| 1 Gravar | **feita, esperando teste no jogo** | 5 voltas, contador 5/5, arquivo aparece |
| 2 Analisar (curvas, pré-análise, celular) | **feita, esperando teste no jogo** | celular mostra mapa e pré-análise bate com o que ele sentiu |
| 3 Ajustar (gosto, regras, aplicar no box, voltar) | não começada | setup novo carrega e o original fica intacto |
| 4 Conversar (voz + `claude -p`) | não começada | fala um problema no box e ele responde por voz usando a telemetria |

## Decisões (com o usuário)
- **Sessão = uma sessão do AC** (da entrada na pista até sair/reiniciar), com todos os stints dentro. Um `.zip` por sessão.
- **Depois da meta continua gravando e contando** (6/5, 7/5...) e segue avisando BOX.
- **Documentação do CSP:** o usuário escolheu "codar já e conferir depois". O `instalar.bat` cria `lua-sdk.zip` na Área de Trabalho; quando chegar, conferir cada função/campo da lista "Não confirmado" abaixo.
- **Fase 2 começou antes do teste da Fase 1, a pedido do usuário** ("já vai fazendo a parte dois e qualquer coisa arrumamos"; ele só podia testar no dia seguinte). As duas fases serão testadas juntas. **Fase 3 só depois do teste e do OK dele.**
- Comunicação Lua ↔ Python (para as Fases 2–4): **arquivos** numa pasta comum para dados pesados (sessões, setups) + **HTTP em 127.0.0.1** com o app Lua perguntando ao servidor a cada 1–2 s (como o telemetrist faz). O app grava mesmo com o Python desligado.

## Fase 1: o que foi feito
- `app/Astelemetria/` (app Lua do CSP, `LAZY = NONE` para gravar com a janela fechada):
  - `Astelemetria.lua`: liga tudo ao CSP (leitura do carro, botão, janelas, callbacks, checagem de funções).
  - `src/nucleo.lua`: regras puras de stint/volta/validade (sem CSP, testável).
  - `src/colunas.lua`: 51 colunas do CSV (23 gerais + 7 por roda × 4). Cada coluna é testada uma vez ao abrir; ausente vira coluna vazia e vai para `csv.ausentes`.
  - `src/sessao.lua`: CSV por volta, `sessao.json`, `.zip`, recuperação de sessões que não viraram zip.
  - `src/log.lua`: log próprio + `ac.log/ac.warn`.
  - `src/config.lua` + `config_padrao.ini`: limites com faixa válida (valor fora da faixa é ajustado e avisado no log).
  - `src/json.lua`: JSON próprio (saída previsível; não depende do `JSON.stringify` do CSP).
- `instalar.bat` → `ferramentas/instalar.ps1`: acha o AC (registro da Steam, libraryfolders.vdf, pastas comuns, ou pergunta), confere CSP (`extension\config` + `dwrite.dll`), recusa se `acs.exe` estiver aberto, copia o app, zipa `extension\internal\lua-sdk` na Área de Trabalho, grava `logs/instalar.log`. **Não foi executado aqui** (sem Windows/PowerShell no container); testar no PC do usuário.
- `ferramentas/verificar_sessao.py` (+ `.bat`): lê `.zip` ou pasta parcial e resume a sessão. Só biblioteca padrão. Base para o leitor da Fase 2.
- `testes/`: `host_falso.lua` (CSP de mentira com tabelas estritas e globais estritas), `simulador.lua` (pista circular com pit lane, box, corte, rodada, batida, teleporte, reinício), `test_fase1.py` (lupa/LuaJIT 2.1). 5 testes passando.

### Regras de volta (src/nucleo.lua)
- Stint começa quando `isInPit` vira falso; termina com `isInPit` e velocidade < `PARADO_NO_BOX_KMH`. Não grava parado no box.
- Volta fecha ao mudar `lapCount` (cruzou a linha) ou como incompleta: `box`, `reset` (`ac.onCarJumped`), `longa` (> `VOLTA_MAX_MINUTOS`), `sessao`.
- Depois da linha, espera `ESPERA_DADOS_AC_SEGUNDOS` pelos dados de `ac.onLapCompleted` (podem chegar antes ou depois de `lapCount` mudar; os dois casos são tratados).
- Motivos (códigos no JSON): `incompleta`, `reset`, `saida_box`, `entrada_box`, `invalida_ac`, `corte`, `rodada`, `batida`, `sem_tempo`. Conta só se não tiver nenhum.
- Corte: `wheelsOutside > RODAS_FORA_MAX` por `CORTE_MIN_SEGUNDOS`. Rodada: β = atan2(|vel_lat|, vel_frente) ≥ `RODADA_ANGULO_GRAUS` acima de `RODADA_VEL_MIN_KMH` por `RODADA_MIN_SEGUNDOS`. Batida: `collisionDepth > BATIDA_PROFUNDIDADE_MIN` acima de `BATIDA_VEL_MIN_KMH`. Eventos guardam tipo, t_ms, spline, dist_m, vel e detalhe.
- +3 no box vale para o próximo stint. Atingir a meta dispara `ac.setMessage('BOX BOX', ...)` uma vez; +3 rearma o aviso.

### Formato do arquivo da sessão (versao_formato 1)
`Documentos\Assetto Corsa\Astelemetria\sessoes\<AAAA-MM-DD_HH-MM-SS>_<carro>_<pista[-layout]>.zip` (sufixo `_2` se repetir):
- `sessao.json`: `formato`, `versao_formato`, `app_versao`, `id`, `criado_em`, `atualizado_em`, `encerrada`, `csp{versao,codigo}`, `carro{id,nome}`, `pista{id,layout,nome,comprimento_m}`, `amostras_por_segundo`, `csv{separador,colunas[{nome,descricao,unidade}],ausentes}`, `funcoes_ausentes`, `config{secao:{chave:valor}}`, `motivos{codigo:texto}`, `stints[{numero,meta,contadas,voltas[],inicio,fim,ar_c,pista_c,setup{ajustes[{nome,rotulo,valor,min,max,passo,unidade,multiplicador,somente_leitura}],arquivo,ini,estado}}]`, `voltas[{numero,stint,arquivo,tempo_ms,conta,contagem,motivos[],eventos[],inteira,fim,amostras,valida_ac,ac{tempo_ms,valida,cortes},hora,ar_c,pista_c,inicio_t,inicio_spline,fim_spline}]`.
- `voltas/volta_NNN.csv`: cabeçalho + linhas; separador `,` (ou `;` se o Lua formatar decimal com vírgula). Colunas: `t_ms,t_s,dist_m,spline,x,y,z,vel_kmh,acelerador,freio,volante,marcha,rpm,g_lat,g_lon,g_vert,yaw,vel_lat,vel_frente,pit,rodas_fora,colisao,valida_ac` + por roda (`fl,fr,rl,rr`): `slip_ang,slip_ratio,temp_in,temp_meio,temp_out,pressao,susp`.
- Enquanto a sessão roda, os mesmos arquivos ficam soltos em `sessoes/_parcial/<id>/`. Na abertura seguinte do app, sessões antigas: se o zip tem tudo (`io.scanZip`), apaga as sobras; senão monta o zip e confere antes de apagar.

## Limitações do CSP descobertas (importante)
- **App Lua não escreve com `io.open`** (`common/secure.lua` do acc-lua-sdk: só leitura). Não dá para acrescentar em arquivo → por isso CSV por volta + zip remontado (a cada `ZIP_A_CADA_VOLTAS` voltas e ao parar no box).
- `ac.getCar()` atualiza **uma vez por quadro gráfico** → amostragem limitada pelo FPS (com FPS < 60 grava no FPS). Acumulador de tempo com limiar 0,95 × período; média exata de 60 Hz em FPS alto.
- CSP limita apps Lua a **2 requisições web simultâneas** (nota do telemetrist) → considerar na Fase 2+.
- Custo medido: ~5 µs por amostra (≈0,3 ms por segundo de jogo) + ~2 ms por volta para juntar o CSV; zip e gravações em segundo plano.

## API do CSP usada e onde foi confirmada
Fontes: `acc-lua-sdk` (código público; os `.d.lua` gerados completos **só existem na pasta do usuário**), apps oficiais do autor do CSP (`app-csp-defaults`, `acc-lua-internal`), `telemetrist`, `SetupLab`.
- Confirmado em código oficial: `ac.getCar(0)`, `ac.getSim()`, `ac.getFolder(ac.FolderID.ACDocuments)`, `ac.onLapCompleted(0, fn(carIndex, lapTime, valid, cuts, lapsCount, splits, lapCrossTime))`, `ac.onCarJumped(0, fn)`, `ac.onSessionStart(fn(sessionIndex, restarted))`, `ac.onRelease`, `ac.ControlButton(id)` + `:onPressed` + `:control(vec2)`, `ac.setMessage(titulo, texto)`, `ac.INIConfig.load` + `:get(secao, chave, padrao)` + `ac.INIConfig.currentSetup()` + `:serialize()`, `io.save/load/saveAsync(path, data, fn(err))/createFileDir/fileExists/dirExists/deleteFile/scanDir/scanZip(path)`, `io.createZipAsync(nil, {nome={filename=...}|{data=...}}, fn(err, dados))`, `ui.pushFont(ui.Font.Huge)`, `ui.textColored`, `ui.button`, `ui.toast`.
- Campos do carro confirmados: `lapCount, lapTimeMs, previousLapTimeMs, isLapValid, isLastLapValid, splinePosition, speedKmh, isInPit, isInPitlane, wheelsOutside, collisionDepth, gas, brake, steer, gear, rpm, position, acceleration (G), localAngularVelocity, localVelocity`; rodas `wheels[0..3]`: `slipAngle, slipRatio, tyreInside/Middle/OutsideTemperature, tyrePressure, suspensionTravel`; sim: `isPaused, isReplayActive, trackLengthM, ambientTemperature, roadTemperature`.
- Confirmados só pelo SetupLab/telemetrist: `ac.getSetupSpinners()` (lista de tabelas `name,label,value,min,max,step,units,displayMultiplier,showClicksMode,readOnly`), `ac.getCarSetupState()`, `ac.loadSetup(path)` (Fase 3), `ac.setClipboardText`, `ac.FolderID.ScriptOrigin`, `ac.FolderID.UserSetups`.
- **Não confirmado (conferir no lua-sdk.zip):** unidade de `steer` (graus?) e convenção de `gear` (-1 R / 0 N?); unidade de `slipAngle` (graus?) e de `localAngularVelocity` (rad/s?); significado/unidade de `collisionDepth`; se `io.createZipAsync` aceita um nome de arquivo como 1º argumento; versão mínima do CSP para `ac.onLapCompleted` e `io.createZipAsync` (o app não exige versão; avisa no log o que faltar).

## Testes
- `pip install lupa segno` e `python -m unittest discover -s testes -v` (da raiz). 22 testes (Fase 1 e 2).
- O host falso dá erro em campo inexistente e em global inexistente: nome errado no app aparece no teste.
- Lembrete: o app espera ~0,5 s depois da linha antes de contar (dados do AC); o simulador roda 1 s extra depois de cada volta.

## Convenções
- Textos para o usuário em português do Brasil, simples. Código e comentários em português.
- `.bat` em ASCII com CRLF; `.ps1` em UTF-8 **com BOM** e CRLF (Windows PowerShell 5.1); `.gitattributes` mantém isso (`-text`).
- Nunca sobrescrever setups do usuário (Fase 3: sempre `chefe_vN`).

## Fase 2: o que foi feito
- **Servidor** `servidor/astelemetria/` (Python ≥ 3.10, só biblioteca padrão + `segno` opcional para QR). `python -m astelemetria [--porta N] [--dados PASTA] [--sem-navegador]`.
  - `pastas.py`: pasta Documentos real via `SHGetKnownFolderPath` (OneDrive); `ASTELEMETRIA_DADOS` troca a pasta (testes).
  - `config.py`: lê o mesmo `astelemetria.ini` (seções `[ANALISE]` e `[SERVIDOR]`), com faixas; recarrega se o arquivo mudar.
  - `sessao.py`: lê `.zip` ou `_parcial/<id>/`; colunas viram listas de float (vazio = NaN); cache por arquivo/mtime; `listar()` com cache de resumo; pasta parcial mais nova que o zip ganha.
  - `analise/pista.py`: **curvas por G lateral** (média de até 8 voltas em grade de 5 m, limiar = max(`CURVA_FRACAO_G_PICO`×pico P95, `CURVA_G_MIN`), mesmo lado, junta gaps ≤ `CURVA_JUNTAR_M`, descarta < `CURVA_COMPRIMENTO_MIN_M`, gira o sinal para começar numa reta). Ápice = ponto mais lento. Ponto A = max(início − `JANELA_ANTES_M`, meio da reta anterior), saída = fim + `SAIDA_EXTRA_M` sem invadir a próxima, ambos presos dentro da volta. **Mapa salvo em `pistas/<pista[-layout]>.json`** na 1ª sessão com ≥ `MAPA_VOLTAS_MIN` voltas válidas e reutilizado sempre (numeração estável); antes disso é "provisório". Celular pode refazer (`/api/pista/refazer`).
  - `analise/curvas.py`: por volta e curva: tempo A→saída, começo da freada (freada que termina mais perto do ápice), vel. mínima/marcha/saída, equilíbrio por zona (média |slip| frente ÷ trás nos pontos com |g_lat| ≥ `G_CURVA_MIN`), trava (|slip_ratio| na freada) e patina (|slip_ratio| acelerando na saída) por roda com duração mínima. **Só razões e valores absolutos** → não depende de unidade (graus/rad) nem do sinal.
  - `analise/preanalise.py`: problema = mesmo (curva, tipo, eixo) em ≥ `PROBLEMA_MIN_VOLTAS` voltas válidas do stint (uma vez por volta); resto vai para "isolados". Incidentes (rodada/batida/corte) viram "Isolado, não é setup". Melhor por curva: volta válida ou invalidada só por incidente longe daquela curva. Texto estilo rádio. Também mudanças de setup entre stints.
  - `servico.py`: cache da análise por (arquivos, mapa, config) e das medidas por volta; histórico de setups (só `sessao.json`, rápido); salvar sessão (`salvas.json` + `analises/<id>.json`); estado ao vivo vindo do jogo (vale 10 s).
  - `servidor.py`: `ThreadingHTTPServer` em 0.0.0.0. **Link secreto** (`config/link_celular.txt`, `?t=` ou cookie `ast_t`) para quem não é 127.0.0.1; `/pc`, `/qr.svg` e `/api/jogo/sync` só locais. Rotas: `/`, `/static/{app.js,estilo.css}`, `/api/info`, `/api/sessoes`, `/api/sessao?id=`, `/api/setups?carro=&pista=`, POST `/api/salvar`, POST `/api/pista/refazer`. Log rotativo em `logs/servidor.log`. Prioridade abaixo do normal no Windows. Abre `/pc` (QR) no navegador.
  - `web/`: página do celular sem dependências (abas Pré, Mapa, Voltas, Setup, Sessões; mapa SVG com x→direita, z→baixo como o map.png do AC; toque na curva abre o melhor). Atualiza a cada 5 s (30 s em sessão antiga).
- **App do jogo** (0.2.0): a cada 2 s faz `web.get` em `http://127.0.0.1:PORTA/api/jogo/sync?sessao=&stint=&cont=&meta=&box=&grav=` (uma requisição por vez; 10 s se o servidor não responder; `web.timeouts` curtos). Resposta em texto: `OK`, `URL <celular>`, `L <linha>` (linhas só com o carro no box = sem stint em andamento). Mostra a pré-análise na janela quando no box e o endereço do celular na janela Config. `[SERVIDOR] PORTA` entrou no `config.lua`.
- `iniciar.bat`: acha Python ≥ 3.10 (`py -3` ou `python`, ignora o atalho da Microsoft Store), cria `.venv` na pasta do código, `pip install -r servidor/requirements.txt` (falha não impede), roda `instalar.ps1 -Atualizar` (copia o app só se algum arquivo mudou e o jogo está fechado; caminho do AC salvo em `%LOCALAPPDATA%\Astelemetria\caminho_ac.txt`) e liga o servidor. **Não executado aqui** (sem Windows).
- Testes: `testes/test_fase2.py` (17) + Fase 1 (5) = 22 passando. `gerador_sessao.py` cria pistas com curvas de raio conhecido e vícios plantados (frente/traseira por zona, trava por roda, patina, incidentes). Integração: app Lua de verdade gravando + `Servico` respondendo o `web.get` + conferência do texto na janela. Teste do link secreto usa o IP de rede da máquina.
- Desempenho medido: 1ª análise de 20 voltas 1,3 s; volta nova 0,06 s; repetida 1 ms.

### Calibrar com dados reais (pendente)
- Limiares `RAZAO_SAIDA_FRENTE/TRASEIRA`, `TRAVA_*`, `PATINA_*`, `G_CURVA_MIN` foram escolhidos sem dado real; conferir com a 1ª sessão do usuário (ver distribuição das razões em `medidas` da análise).
- **Orientação do mapa:** desenhado com x→direita e z→baixo (igual ao telemetrist e ao map.png do AC); pedir ao usuário se apareceu espelhado.
- Lado da curva (esquerda/direita) **não é mostrado** porque o sinal de `acceleration.x` e a orientação dos eixos não foram confirmados.

## Próximo (Fase 3, só depois do teste e do OK do usuário)
- Receber `lua-sdk.zip` e conferir a lista "Não confirmado"; ajustar unidades em `src/colunas.lua`.
- Perguntas de gosto (uma por vez), propostas por regras a partir dos `problemas`, até 3 mudanças por rodada, conferir contra `setup.ajustes` (min/max/passo), salvar `chefe_vN.ini` (nunca sobrescrever), carregar só no box com confirmação (`ac.loadSetup`, ver SetupLab), comparar antes/depois e oferecer voltar.
