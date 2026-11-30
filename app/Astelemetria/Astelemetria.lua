-- Astelemetria: app do CSP que grava a telemetria das suas voltas.
--
-- Fase 1: grava ~60 amostras por segundo, conta as voltas válidas de cada
-- stint (5, +3 num botão do volante ou teclado), avisa BOX quando completa e
-- salva um arquivo .zip por sessão em Documentos\Assetto Corsa\Astelemetria\sessoes.
--
-- As regras de volta ficam em src/nucleo.lua (testável fora do jogo); aqui só
-- ligamos isso ao CSP: leitura do carro, botões, janelas e arquivos.

local VERSAO = '0.2.0'

local Config = require('src/config')
local Nucleo = require('src/nucleo')
local Colunas = require('src/colunas')
local Sessao = require('src/sessao')
local Log = require('src/log')

local car = ac.getCar(0)
local sim = ac.getSim()

---------------------------------------------------------------------------
-- Utilidades

local function resolver(caminho)
  local v = _G
  for parte in caminho:gmatch('[^%.]+') do
    if type(v) ~= 'table' and type(v) ~= 'userdata' then return nil end
    local ok, prox = pcall(function() return v[parte] end)
    if not ok then return nil end
    v = prox
    if v == nil then return nil end
  end
  return v
end

-- Chama uma função do CSP sem deixar um erro derrubar o app. Aceita também
-- funções expostas como cdata (algumas versões do CSP fazem isso).
local function chamar(f, ...)
  if f == nil then return nil end
  local ok, a, b = pcall(f, ...)
  if ok then return a, b end
  return nil
end

local function limparNome(s)
  s = tostring(s or ''):gsub('[^%w%-]', '_'):gsub('_+', '_')
  if #s > 40 then s = s:sub(1, 40) end
  return s
end

local function formatarTempo(ms)
  if type(ms) ~= 'number' or ms <= 0 then return '--:--.---' end
  local total = math.floor(ms + 0.5)
  return string.format('%d:%02d.%03d', math.floor(total / 60000), math.floor(total / 1000) % 60, total % 1000)
end

---------------------------------------------------------------------------
-- Pastas, log e checagem do CSP

local PASTA_DOCS = chamar(ac.getFolder, ac.FolderID and ac.FolderID.ACDocuments) or '.'
local BASE = PASTA_DOCS .. '/Astelemetria'
local PASTA_APP = chamar(ac.getFolder, ac.FolderID and ac.FolderID.ScriptOrigin) or __dirname or '.'
local ARQ_LOG = BASE .. '/logs/astelemetria_lua.log'
local ARQ_CONFIG = BASE .. '/config/astelemetria.ini'

local host = {
  load = io.load, save = io.save, saveAsync = io.saveAsync,
  createFileDir = io.createFileDir, createZipAsync = io.createZipAsync,
  scanZip = io.scanZip, scanDir = io.scanDir, deleteFile = io.deleteFile,
  fileExists = io.fileExists, dirExists = io.dirExists,
  acLog = ac.log, acWarn = ac.warn,
}

local versaoCSP = tostring(chamar(ac.getPatchVersion) or '?')
local codigoCSP = chamar(ac.getPatchVersionCode)

Log.iniciar(host, ARQ_LOG, string.format('Astelemetria %s | CSP %s (%s) | pasta %s',
  VERSAO, versaoCSP, tostring(codigoCSP), BASE))

-- Funções que o app usa. As marcadas com true são indispensáveis.
local FUNCOES = {
  { 'ac.getCar', true }, { 'ac.getSim', true }, { 'ac.getFolder', true },
  { 'io.save', true }, { 'io.load', true }, { 'io.createFileDir', true },
  { 'io.saveAsync' }, { 'io.createZipAsync' }, { 'io.scanZip' }, { 'io.scanDir' },
  { 'io.deleteFile' }, { 'io.fileExists' }, { 'io.dirExists' },
  { 'ac.onLapCompleted' }, { 'ac.onCarJumped' }, { 'ac.onSessionStart' }, { 'ac.onRelease' },
  { 'ac.ControlButton' }, { 'ac.setMessage' }, { 'ac.setClipboardText' },
  { 'ac.getSetupSpinners' }, { 'ac.getCarSetupState' }, { 'ac.INIConfig.load' }, { 'ac.INIConfig.currentSetup' },
  { 'ac.getCarID' }, { 'ac.getCarName' }, { 'ac.getTrackID' }, { 'ac.getTrackLayout' }, { 'ac.getTrackName' },
  { 'ui.toast' }, { 'web.get' }, { 'web.timeouts' },
}
local faltando, faltandoGrave = {}, {}
for _, f in ipairs(FUNCOES) do
  local v = resolver(f[1])
  local tipo = type(v)
  local ok = tipo == 'function' or tipo == 'cdata'
    or (tipo == 'table' and getmetatable(v) and getmetatable(v).__call ~= nil)
  if not ok then
    faltando[#faltando + 1] = f[1]
    if f[2] then faltandoGrave[#faltandoGrave + 1] = f[1] end
  end
end
if #faltando > 0 then
  Log.aviso('funções do CSP que não encontrei: ' .. table.concat(faltando, ', '))
else
  Log.info('todas as funções do CSP usadas pelo app foram encontradas')
end

local erroFatal = nil
if #faltandoGrave > 0 or not car or not sim then
  erroFatal = 'Seu CSP não tem: ' .. table.concat(faltandoGrave, ', ') .. '. Atualize o CSP.'
  Log.erro(erroFatal)
end

---------------------------------------------------------------------------
-- Configuração (cria a cópia editável na primeira vez)

local function carregarConfig()
  if not chamar(io.fileExists, ARQ_CONFIG) then
    local padrao = chamar(io.load, PASTA_APP .. '/config_padrao.ini')
    if type(padrao) == 'string' and #padrao > 0 then
      chamar(io.createFileDir, ARQ_CONFIG)
      chamar(io.save, ARQ_CONFIG, padrao)
      Log.info('config criada em', ARQ_CONFIG)
    else
      Log.aviso('não achei config_padrao.ini na pasta do app; usando valores padrão')
    end
  end
  local ler = nil
  local ini = ac.INIConfig and chamar(ac.INIConfig.load, ARQ_CONFIG)
  if ini then
    ler = function(secao, chave, padrao) return ini:get(secao, chave, padrao) end
  else
    Log.aviso('não consegui ler', ARQ_CONFIG, '- usando valores padrão')
  end
  local cfg, avisos = Config.montar(ler)
  for _, a in ipairs(avisos) do Log.aviso('config: ' .. a) end
  return cfg
end

local cfg = carregarConfig()
local PERIODO = 1 / cfg.AMOSTRAS_POR_SEGUNDO

-- Separador do CSV: vírgula, a não ser que o número saia com vírgula decimal.
local SEPARADOR = (string.format('%.1f', 1.5) == '1.5') and ',' or ';'
if SEPARADOR ~= ',' then Log.aviso('números saem com vírgula decimal; CSV usando ";"') end

---------------------------------------------------------------------------
-- Leitura do carro

local ctx = { t = 0, compPista = 0 }

local function compPista()
  local m = sim and tonumber(sim.trackLengthM) or 0
  return (m and m > 0) and m or 0
end
ctx.compPista = compPista()

local colunas = Colunas.preparar(car, ctx, SEPARADOR)
if #colunas.ausentes > 0 then
  Log.aviso('colunas sem dado neste CSP (ficam vazias): ' .. table.concat(colunas.ausentes, ', '))
end

-- Cada campo do estado é testado uma vez. Campo que não existe vira um valor padrão.
local function campo(nome, ler, padrao, indispensavel)
  local ok, v = pcall(ler)
  if ok and v ~= nil then return ler end
  if indispensavel then
    erroFatal = erroFatal or ('O CSP não informa ' .. nome .. '. Atualize o CSP.')
    Log.erro('campo indispensável ausente:', nome, ok and 'nil' or tostring(v))
  else
    Log.aviso('campo ausente:', nome, '- usando', tostring(padrao))
  end
  return function() return padrao end
end

local atan2 = math.atan2 or math.atan
local L = {}
if car then
  L.lapCount = campo('lapCount', function() return car.lapCount end, 0, true)
  L.lapTimeMs = campo('lapTimeMs', function() return car.lapTimeMs end, 0, true)
  L.spline = campo('splinePosition', function() return car.splinePosition end, 0, true)
  L.vel = campo('speedKmh', function() return car.speedKmh end, 0, true)
  L.noPitlane = campo('isInPitlane', function() return car.isInPitlane end, false, true)
  L.noBox = campo('isInPit', function() return car.isInPit end, false, true)
  L.previousLapTimeMs = campo('previousLapTimeMs', function() return car.previousLapTimeMs end, 0)
  L.isLastLapValid = campo('isLastLapValid', function() return car.isLastLapValid end, true)
  L.isLapValid = campo('isLapValid', function() return car.isLapValid end, true)
  L.rodasFora = campo('wheelsOutside', function() return car.wheelsOutside end, 0)
  L.colisao = campo('collisionDepth', function() return car.collisionDepth end, 0)
  L.beta = campo('localVelocity', function()
    local lv = car.localVelocity
    local vx, vz = lv.x, lv.z
    if vx * vx + vz * vz < 4 then return 0 end   -- abaixo de 2 m/s não faz sentido
    return math.deg(atan2(math.abs(vx), vz))
  end, 0)
end

local e = {}
local function lerEstado()
  e.t = ctx.t
  e.compPista = ctx.compPista
  e.lapCount = L.lapCount()
  e.lapTimeMs = L.lapTimeMs()
  e.spline = L.spline()
  e.vel = L.vel()
  e.noPitlane = L.noPitlane()
  e.noBox = L.noBox()
  e.previousLapTimeMs = L.previousLapTimeMs()
  e.isLastLapValid = L.isLastLapValid()
  e.isLapValid = L.isLapValid()
  e.rodasFora = L.rodasFora()
  e.colisao = L.colisao()
  e.beta = L.beta()
  return e
end

local function fazerLinha()
  local ok, linha = pcall(colunas.linha, colunas, car, ctx)
  if ok then return linha end
  return colunas:linhaSegura(car, ctx)
end

-- Setup do carro na saída do box: ajustes (com limites) e o arquivo .ini atual.
local function lerSetup()
  local r = {}
  local lista = chamar(ac.getSetupSpinners)
  if type(lista) == 'table' then
    r.ajustes = {}
    for _, s in ipairs(lista) do
      if type(s) == 'table' and s.name then
        r.ajustes[#r.ajustes + 1] = {
          nome = tostring(s.name),
          rotulo = s.label and tostring(s.label) or '',
          valor = tonumber(s.value), min = tonumber(s.min), max = tonumber(s.max),
          passo = tonumber(s.step), unidade = s.units and tostring(s.units) or '',
          multiplicador = tonumber(s.displayMultiplier),
          somente_leitura = s.readOnly and true or false,
        }
      end
    end
  end
  local ini = ac.INIConfig and chamar(ac.INIConfig.currentSetup)
  if ini then
    r.arquivo = ini.filename and tostring(ini.filename) or nil
    local ok, texto = pcall(function() return ini:serialize() end)
    if ok and type(texto) == 'string' then r.ini = texto end
  end
  local estado, motivo = chamar(ac.getCarSetupState)
  if estado ~= nil then
    r.estado = tostring(estado)
    r.estado_motivo = motivo and tostring(motivo) or nil
  end
  return r
end

local function temperaturas()
  local ar = sim and tonumber(sim.ambientTemperature)
  local pista = sim and tonumber(sim.roadTemperature)
  return ar and math.floor(ar * 10 + 0.5) / 10, pista and math.floor(pista * 10 + 0.5) / 10
end

---------------------------------------------------------------------------
-- Sessão

local nucleo, sessao
local avisoTela = nil      -- { texto, ate } mensagem rápida na janela
local relogio = 0

local function avisarNaTela(texto, segundos)
  avisoTela = { texto = texto, ate = relogio + (segundos or 4) }
end

local function mensagemJogo(titulo, texto)
  chamar(ac.setMessage, titulo, texto)
end

local function textoMotivos(v)
  local partes = {}
  for _, m in ipairs(v.motivos or {}) do partes[#partes + 1] = Nucleo.MOTIVOS[m] or m end
  return table.concat(partes, ', ')
end

local function novaSessao()
  local carroID = tostring(chamar(ac.getCarID, 0) or 'carro')
  local pistaID = tostring(chamar(ac.getTrackID) or 'pista')
  local layout = chamar(ac.getTrackLayout)
  layout = (type(layout) == 'string' and layout ~= '') and layout or nil
  local id = os.date('%Y-%m-%d_%H-%M-%S') .. '_' .. limparNome(carroID) .. '_'
    .. limparNome(pistaID .. (layout and ('-' .. layout) or ''))
  -- duas sessões no mesmo segundo (reinício rápido) não podem dividir o arquivo
  local base, n = id, 1
  while chamar(io.dirExists, BASE .. '/sessoes/_parcial/' .. id)
    or chamar(io.fileExists, BASE .. '/sessoes/' .. id .. '.zip') do
    n = n + 1
    id = base .. '_' .. n
  end

  local saida = {}
  nucleo = Nucleo.novo(cfg, saida)
  local meta = {
    formato = 'astelemetria-sessao',
    versao_formato = 1,
    app_versao = VERSAO,
    id = id,
    criado_em = os.date('%Y-%m-%d %H:%M:%S'),
    csp = { versao = versaoCSP, codigo = tonumber(codigoCSP) },
    carro = { id = carroID, nome = tostring(chamar(ac.getCarName, 0) or carroID) },
    pista = { id = pistaID, layout = layout, nome = tostring(chamar(ac.getTrackName) or pistaID),
              comprimento_m = ctx.compPista },
    amostras_por_segundo = cfg.AMOSTRAS_POR_SEGUNDO,
    csv = { separador = SEPARADOR, colunas = colunas.descricao, ausentes = colunas.ausentes },
    funcoes_ausentes = faltando,
    config = cfg.secoes,
    motivos = Nucleo.MOTIVOS,
    stints = nucleo.stints,
    voltas = nucleo.voltas,
    encerrada = false,
  }
  sessao = Sessao.nova(host, BASE, id, meta, cfg)

  function saida.stintIniciado(s)
    s.inicio = os.date('%Y-%m-%d %H:%M:%S')
    s.ar_c, s.pista_c = temperaturas()
    s.setup = lerSetup()
    Log.info(string.format('stint %d começou (meta %d voltas, %d ajustes de setup lidos)',
      s.numero, s.meta, s.setup.ajustes and #s.setup.ajustes or 0))
    sessao:salvarMeta()
  end

  function saida.stintFechado(s)
    s.fim = os.date('%Y-%m-%d %H:%M:%S')
    Log.info(string.format('stint %d terminou no box: %d/%d voltas válidas', s.numero, s.contadas, s.meta))
    sessao:salvarMeta()
    sessao:montarZip()
  end

  function saida.voltaFechada(v, linhas)
    v.hora = os.date('%H:%M:%S')
    v.ar_c, v.pista_c = temperaturas()
    sessao:salvarVolta(v, linhas, colunas.cabecalho)
    Log.info(string.format('volta %d (stint %s): %s, %d amostras, %s', v.numero, tostring(v.stint),
      formatarTempo(v.tempo_ms), v.amostras, v.conta and ('CONTOU ' .. tostring(v.contagem)) or ('não contou: ' .. textoMotivos(v))))
    if v.conta then
      avisarNaTela(string.format('Volta válida %s', formatarTempo(v.tempo_ms)))
    elseif v.fim == 'linha' then
      avisarNaTela('Não contou: ' .. textoMotivos(v), 6)
    end
  end

  function saida.alertaBox(s)
    local txt = string.format('%d/%d voltas válidas. Volte pro box.', s.contadas, s.meta)
    mensagemJogo('BOX BOX', txt)
    Log.info('aviso de box:', txt)
  end

  function saida.evento(ev)
    Log.info(string.format('evento %s em %s m (%.0f km/h)', ev.tipo, tostring(ev.dist_m or ev.spline), ev.vel_kmh or 0))
  end

  Log.info('sessão nova:', id)
end

local function encerrarSessao(agoraMesmo)
  if not nucleo then return end
  pcall(nucleo.encerrar, nucleo)
  pcall(sessao.encerrar, sessao, agoraMesmo)
end

local function reiniciarSessao(motivo)
  Log.info('reiniciando sessão:', motivo)
  encerrarSessao(false)
  novaSessao()
end

local function maisVoltas()
  if not nucleo then return end
  local meta, noStint = nucleo:maisVoltas()
  local txt = noStint and string.format('+%d voltas: meta agora %d', cfg.EXTRA_POR_TOQUE, meta)
    or string.format('+%d voltas no próximo stint: meta %d', cfg.EXTRA_POR_TOQUE, meta)
  mensagemJogo('Astelemetria', txt)
  avisarNaTela(txt)
  Log.info(txt)
end

---------------------------------------------------------------------------
-- Inicialização

local botaoMais3 = nil
if not erroFatal then
  novaSessao()
  pcall(Sessao.recuperarAntigas, host, BASE, sessao.id)

  if ac.onLapCompleted then
    local ok, err = pcall(ac.onLapCompleted, 0, function(carIndex, lapTime, valid, cuts)
      if carIndex ~= nil and carIndex ~= 0 then return end
      if nucleo then pcall(nucleo.voltaAC, nucleo, tonumber(lapTime), valid, tonumber(cuts)) end
    end)
    if not ok then Log.aviso('ac.onLapCompleted falhou:', err) end
  end
  if ac.onCarJumped then
    local ok, err = pcall(ac.onCarJumped, 0, function()
      if nucleo then pcall(nucleo.salto, nucleo) end
    end)
    if not ok then Log.aviso('ac.onCarJumped falhou:', err) end
  end
  if ac.onSessionStart then
    local ok, err = pcall(ac.onSessionStart, function(sessionIndex, restarted)
      if nucleo and (#nucleo.voltas > 0 or nucleo.stint ~= nil) then
        reiniciarSessao(string.format('sessão do AC começou (índice %s, reinício %s)', tostring(sessionIndex), tostring(restarted)))
      end
    end)
    if not ok then Log.aviso('ac.onSessionStart falhou:', err) end
  end
  if ac.onRelease then
    pcall(ac.onRelease, function()
      Log.info('app fechando')
      encerrarSessao(true)
      Log.salvar(true)
    end)
  end
  if ac.ControlButton then
    local ok, btn = pcall(ac.ControlButton, '__APP_ASTELEMETRIA_MAIS_VOLTAS')
    if ok and btn then
      botaoMais3 = btn
      local ok2, err = pcall(function() btn:onPressed(maisVoltas) end)
      if not ok2 then Log.aviso('botão +3: onPressed falhou:', err) end
    else
      Log.aviso('não consegui criar o botão +3:', btn)
    end
  end
end

---------------------------------------------------------------------------
-- Laço principal

local acumulado = 0
local statusAtual = 'iniciando'

---------------------------------------------------------------------------
-- Conversa com o servidor do PC (iniciar.bat)
--
-- A cada 2 s o app manda o estado (sessão, stint, contador, se está no box)
-- para http://127.0.0.1:PORTA/api/jogo/sync. A resposta é texto simples:
--   OK
--   URL <endereço do celular>
--   L <linha da pré-análise>      (só quando o carro está no box)
-- Uma requisição por vez (o CSP deixa no máximo 2 por app). Se o servidor
-- estiver desligado, tenta de novo a cada 10 s; a gravação não depende dele.

local servidor = { estado = 'desconhecido', linhas = nil, url = nil, ocupado = false, proxima = 1 }
local INTERVALO_SERVIDOR, INTERVALO_SEM_SERVIDOR = 2, 10

if web and web.timeouts then
  pcall(web.timeouts, 1000, 1500, 2000, 4000)
end

local function codificarUrl(texto)
  return (tostring(texto or ''):gsub('[^%w%-_%.]', function(c) return string.format('%%%02X', c:byte()) end))
end

local function lerResposta(corpo)
  local linhas, url = {}, nil
  for linha in tostring(corpo or ''):gmatch('[^\r\n]+') do
    if linha:sub(1, 4) == 'URL ' then
      url = linha:sub(5)
    elseif linha:sub(1, 2) == 'L ' then
      linhas[#linhas + 1] = linha:sub(3)
    end
  end
  return linhas, url
end

-- No box = sem stint em andamento (vale também com o jogo pausado no box).
local function estaNoBox()
  return nucleo ~= nil and nucleo.stint == nil and statusAtual ~= 'replay' and statusAtual ~= 'iniciando'
end

local function conversarComServidor()
  if servidor.ocupado or relogio < servidor.proxima or not (web and web.get) or not nucleo then return end
  local p = nucleo:painel()
  local noBox = estaNoBox()
  local ultimo = nucleo.stints[#nucleo.stints]
  local stint = p.stint or (ultimo and ultimo.numero) or 0
  local cont, meta = p.contadas, p.meta
  if not p.gravando and ultimo then cont, meta = ultimo.contadas, ultimo.meta end
  local url = string.format('http://127.0.0.1:%d/api/jogo/sync?sessao=%s&stint=%d&cont=%d&meta=%d&box=%d&grav=%d',
    cfg.PORTA, codificarUrl(sessao and sessao.id), stint, cont or 0, meta or 0, noBox and 1 or 0, p.gravando and 1 or 0)
  servidor.ocupado = true
  local ok, err = pcall(web.get, url, function(erro, resposta)
    servidor.ocupado = false
    local antes = servidor.estado
    if erro or not resposta or resposta.status ~= 200 then
      servidor.estado = 'offline'
      servidor.proxima = relogio + INTERVALO_SEM_SERVIDOR
      if antes ~= 'offline' then Log.info('servidor do PC não respondeu (iniciar.bat ligado?)', tostring(erro or (resposta and resposta.status))) end
      return
    end
    local linhas, urlCelular = lerResposta(resposta.body)
    servidor.estado = 'ok'
    servidor.url = urlCelular or servidor.url
    servidor.linhas = (#linhas > 0) and linhas or (noBox and servidor.linhas or nil)
    servidor.proxima = relogio + INTERVALO_SERVIDOR
    if antes ~= 'ok' then Log.info('conectado ao servidor do PC; celular:', tostring(servidor.url)) end
  end)
  if not ok then
    servidor.ocupado = false
    servidor.estado = 'offline'
    servidor.proxima = relogio + INTERVALO_SEM_SERVIDOR
    Log.aviso('web.get falhou:', err)
  end
end

function script.update(dt)
  relogio = relogio + dt
  Log.tick(dt)
  if erroFatal or not nucleo then return end
  if sim.isReplayActive then statusAtual = 'replay'; return end
  conversarComServidor()
  if sim.isPaused then statusAtual = 'pausado'; return end

  ctx.t = ctx.t + dt
  acumulado = acumulado + dt
  if acumulado < PERIODO * 0.95 then return end
  acumulado = acumulado - PERIODO
  if acumulado > PERIODO then acumulado = PERIODO end

  local ok, r = pcall(function()
    ctx.compPista = compPista()
    return nucleo:tick(lerEstado(), fazerLinha)
  end)
  if not ok then
    Log.erro('erro na gravação:', r)
    statusAtual = 'erro'
  elseif r == 'reinicio' then
    reiniciarSessao('contador de voltas do AC voltou para trás')
  else
    statusAtual = r
  end
end

---------------------------------------------------------------------------
-- Janelas

local COR_VERDE = rgbm(0.3, 1, 0.4, 1)
local COR_AMARELO = rgbm(1, 0.8, 0.2, 1)
local COR_VERMELHO = rgbm(1, 0.25, 0.25, 1)
local COR_CINZA = rgbm(0.7, 0.7, 0.7, 1)
local COR_BRANCO = rgbm(1, 1, 1, 1)

function script.windowMain(dt)
  if erroFatal then
    ui.textColored('ERRO', COR_VERMELHO)
    ui.textWrapped(erroFatal)
    ui.textWrapped('Log: ' .. ARQ_LOG)
    return
  end
  local p = nucleo:painel()

  if statusAtual == 'pausado' then
    ui.textColored('● pausado', COR_AMARELO)
  elseif statusAtual == 'replay' then
    ui.textColored('● replay (não grava)', COR_AMARELO)
  elseif statusAtual == 'erro' then
    ui.textColored('● erro: veja o log', COR_VERMELHO)
  elseif p.gravando then
    ui.textColored('● gravando - stint ' .. tostring(p.stint), COR_VERDE)
  else
    ui.textColored('● no box: grava quando sair', COR_CINZA)
  end

  ui.pushFont(ui.Font.Huge)
  ui.textColored(string.format('%d/%d', p.contadas, p.meta), p.box and COR_VERMELHO or COR_BRANCO)
  ui.popFont()
  ui.textColored('voltas válidas', COR_CINZA)

  if p.box then
    ui.pushFont(ui.Font.Title)
    ui.textColored('BOX BOX', COR_VERMELHO)
    ui.popFont()
    ui.textColored('Meta batida. Volte pro box.', COR_VERMELHO)
  end

  local v = p.ultima
  if v then
    if v.conta then
      ui.textColored('Última: ' .. formatarTempo(v.tempo_ms) .. '  (contou)', COR_VERDE)
    else
      ui.textColored('Última: ' .. formatarTempo(v.tempo_ms) .. '  (não contou)', COR_AMARELO)
      ui.textWrapped(textoMotivos(v))
    end
  end

  if avisoTela and relogio < avisoTela.ate then
    ui.textColored(avisoTela.texto, rgbm(0.4, 0.85, 1, 1))
  end

  if ui.button(string.format('+%d voltas', cfg.EXTRA_POR_TOQUE), vec2(ui.availableSpaceX(), 34)) then
    maisVoltas()
  end

  -- pré-análise do servidor, só com o carro parado no box
  if estaNoBox() then
    ui.separator()
    if servidor.estado == 'ok' and servidor.linhas then
      ui.textColored('PRÉ-ANÁLISE', rgbm(0.4, 0.85, 1, 1))
      for _, linha in ipairs(servidor.linhas) do ui.textWrapped(linha) end
    elseif servidor.estado == 'offline' then
      ui.textColored('Servidor do PC desligado.', COR_CINZA)
      ui.textWrapped('Dê dois cliques no iniciar.bat para ver a pré-análise aqui e no celular.')
    elseif #nucleo.voltas > 0 then
      ui.textColored('Buscando a pré-análise...', COR_CINZA)
    end
  end

  ui.separator()
  if sessao.zipPronto then
    ui.textColored(string.format('Arquivo: %s (%d voltas)', sessao.nomeZip, sessao.zipVoltas), COR_CINZA)
  else
    ui.textColored('Arquivo .zip aparece após ' .. cfg.ZIP_A_CADA_VOLTAS .. ' voltas ou no box', COR_CINZA)
  end
  if Log.erros > 0 then
    ui.textColored(string.format('%d erro(s): veja o log (janela Astelemetria Config)', Log.erros), COR_VERMELHO)
  end
end

function script.windowSettings(dt)
  ui.text('Botão que soma +' .. cfg.EXTRA_POR_TOQUE .. ' voltas:')
  if botaoMais3 then
    botaoMais3:control(vec2(-0.1, 0))
    ui.textWrapped('Clique no campo acima e aperte o botão do volante (ou tecla) que você quer usar.')
  else
    ui.textColored('Seu CSP não deixou criar o botão. Use o botão na janela principal.', COR_AMARELO)
  end
  ui.separator()
  ui.text('Pasta dos arquivos:')
  ui.textWrapped(BASE)
  if ui.button('Copiar caminho da pasta') then
    chamar(ac.setClipboardText, BASE)
    avisarNaTela('Caminho copiado')
  end
  ui.textWrapped('Sessões: ' .. BASE .. '/sessoes')
  ui.textWrapped('Limites: ' .. ARQ_CONFIG)
  ui.textWrapped('Log: ' .. ARQ_LOG)
  ui.separator()
  if servidor.estado == 'ok' and servidor.url then
    ui.text('Celular (mesmo Wi-Fi):')
    ui.textWrapped(servidor.url)
    if ui.button('Copiar endereço do celular') then
      chamar(ac.setClipboardText, servidor.url)
      avisarNaTela('Endereço copiado')
    end
  else
    ui.textColored('Servidor do PC: ' .. (servidor.estado == 'offline' and 'desligado (rode o iniciar.bat)' or 'procurando...'), COR_CINZA)
  end
  ui.separator()
  ui.textColored('CSP ' .. versaoCSP, COR_CINZA)
  if sessao then ui.textColored('Sessão: ' .. sessao.id, COR_CINZA) end
  if #faltando > 0 then
    ui.textColored('Funções ausentes: ' .. table.concat(faltando, ', '), COR_AMARELO)
  end
  if #colunas.ausentes > 0 then
    ui.textColored('Colunas vazias: ' .. table.concat(colunas.ausentes, ', '), COR_AMARELO)
  end
  ui.textColored(string.format('Erros: %d   Avisos: %d', Log.erros, Log.avisos), COR_CINZA)
end
