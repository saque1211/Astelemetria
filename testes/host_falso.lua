-- Host falso do CSP para testar o app fora do jogo (LuaJIT via lupa).
--
-- Imita só o que o Astelemetria usa. Tabelas de estado do carro são
-- "estritas": ler um campo que não existe dá erro, como numa estrutura FFI do
-- CSP — assim um nome de campo errado no app aparece aqui.
--
-- Funções Python injetadas antes de carregar este arquivo:
--   PY.fazerZip(entradas) -> bytes     PY.listarZip(caminho) -> {nomes}
--   PY.listarPasta(pasta, mascara) -> {nomes}

local Falso = {}
_G.Falso = Falso

local function estrita(t, nome)
  return setmetatable(t, {
    __index = function(_, k) error(nome .. ' não tem o campo ' .. tostring(k), 2) end,
  })
end

local function vec3(x, y, z) return estrita({ x = x or 0, y = y or 0, z = z or 0 }, 'vec3') end
_G.vec2 = function(x, y) return { x = x or 0, y = y or 0 } end
_G.rgbm = function(r, g, b, m) return { r = r, g = g, b = b, m = m } end

local rodas = {}
for i = 0, 3 do
  rodas[i] = estrita({
    slipAngle = 0, slipRatio = 0, tyreInsideTemperature = 80, tyreMiddleTemperature = 82,
    tyreOutsideTemperature = 78, tyrePressure = 27.5, suspensionTravel = 0.05,
  }, 'ac.StateWheel')
end

Falso.carro = estrita({
  lapCount = 0, lapTimeMs = 0, previousLapTimeMs = 0, isLastLapValid = true, isLapValid = true,
  splinePosition = 0.98, speedKmh = 0, isInPitlane = true, isInPit = true, wheelsOutside = 0,
  collisionDepth = 0, gas = 0, brake = 0, steer = 0, gear = 0, rpm = 900,
  position = vec3(0, 0, 0), acceleration = vec3(0, 0, 0), localAngularVelocity = vec3(0, 0, 0),
  localVelocity = vec3(0, 0, 0), wheels = estrita(rodas, 'wheels'),
}, 'ac.StateCar')

Falso.sim = estrita({
  isPaused = false, isReplayActive = false, trackLengthM = 4000,
  ambientTemperature = 24.3, roadTemperature = 31.7,
}, 'ac.StateSim')

Falso.pastaDocs = '/tmp/astelemetria_docs'
Falso.pastaApp = '.'
Falso.mensagens = {}
Falso.botoes = {}
Falso.cb = { volta = {}, salto = {}, sessao = {}, release = {} }
Falso.filaAsync = {}
Falso.logCsp = {}

-- Operações "assíncronas" rodam no próximo Falso.processar(), como no jogo.
local function depois(f) Falso.filaAsync[#Falso.filaAsync + 1] = f end
function Falso.processar()
  local fila = Falso.filaAsync
  Falso.filaAsync = {}
  for _, f in ipairs(fila) do f() end
  return #fila
end

local function lerArquivo(caminho)
  local f = _G.io_original.open(caminho, 'rb')
  if not f then return nil end
  local d = f:read('*a')
  f:close()
  return d
end

local function escreverArquivo(caminho, dados)
  local f = assert(_G.io_original.open(caminho, 'wb'))
  f:write(dados)
  f:close()
  return true
end

local function criarPastaDoArquivo(caminho)
  local pasta = caminho:match('^(.*)/[^/]*$')
  if pasta then os.execute('mkdir -p "' .. pasta .. '"') end
end

_G.io_original = io
_G.io = {
  load = function(caminho, padrao) return lerArquivo(caminho) or padrao end,
  save = function(caminho, dados) criarPastaDoArquivo(caminho); return escreverArquivo(caminho, dados) end,
  saveAsync = function(caminho, dados, cb)
    assert(type(dados) == 'string', 'saveAsync: dados precisa ser texto')
    depois(function()
      criarPastaDoArquivo(caminho)
      escreverArquivo(caminho, dados)
      if cb then cb(nil) end
    end)
  end,
  createFileDir = function(caminho) criarPastaDoArquivo(caminho); return true end,
  fileExists = function(caminho) return lerArquivo(caminho) ~= nil end,
  dirExists = function(caminho) return PY.pastaExiste(caminho) end,
  deleteFile = function(caminho) return os.remove(caminho) ~= nil end,
  scanDir = function(pasta, mascara) return PY.listarPasta(pasta, mascara or '*') end,
  scanZip = function(caminho) return PY.listarZip(caminho) end,
  createZipAsync = function(destino, arquivos, cb)
    assert(destino == nil, 'o app deve pedir o zip em memória')
    local entradas = {}
    for nome, v in pairs(arquivos) do
      assert(type(v) == 'table', 'entrada do zip deve ser tabela')
      if v.filename then
        local d = lerArquivo(v.filename)
        assert(d, 'arquivo do zip não existe: ' .. v.filename)
        entradas[#entradas + 1] = { nome, d }
      else
        assert(type(v.data) == 'string', 'entrada do zip sem data')
        entradas[#entradas + 1] = { nome, v.data }
      end
    end
    depois(function() cb(nil, PY.fazerZip(entradas)) end)
  end,
}

local INI = {}
INI.__index = INI
function INI:get(secao, chave, padrao)
  local s = self.dados[secao]
  local v = s and s[chave]
  if v == nil then return padrao end
  if type(padrao) == 'number' then return tonumber(v) or padrao end
  return v
end
local function parseIni(texto)
  local dados, secao = {}, nil
  for linha in (texto or ''):gmatch('[^\r\n]+') do
    linha = linha:gsub(';.*$', ''):match('^%s*(.-)%s*$')
    local s = linha:match('^%[(.+)%]$')
    if s then
      secao = s
      dados[secao] = dados[secao] or {}
    elseif secao then
      local k, v = linha:match('^([%w_]+)%s*=%s*(.-)$')
      if k then dados[secao][k] = v end
    end
  end
  return setmetatable({ dados = dados }, INI)
end

local Botao = {}
Botao.__index = Botao
function Botao:onPressed(cb) self.cb = cb; return self end
function Botao:control(tamanho) self.desenhado = true end

_G.ac = {
  FolderID = { ACDocuments = 1, ScriptOrigin = 2 },
  getFolder = function(id)
    if id == 1 then return Falso.pastaDocs end
    if id == 2 then return Falso.pastaApp end
    return nil
  end,
  getCar = function(i) if i == 0 then return Falso.carro end end,
  getSim = function() return Falso.sim end,
  getPatchVersion = function() return '0.2.x-falso' end,
  getPatchVersionCode = function() return 9999 end,
  getCarID = function() return 'ks_mazda_mx5_cup' end,
  getCarName = function() return 'Mazda MX-5 Cup' end,
  getTrackID = function() return 'magione' end,
  getTrackLayout = function() return '' end,
  getTrackName = function() return 'Magione' end,
  log = function(...) Falso.logCsp[#Falso.logCsp + 1] = table.concat({ ... }, ' ') end,
  warn = function(...) Falso.logCsp[#Falso.logCsp + 1] = 'WARN ' .. table.concat({ ... }, ' ') end,
  setMessage = function(t, m) Falso.mensagens[#Falso.mensagens + 1] = t .. ': ' .. m end,
  setClipboardText = function() end,
  onLapCompleted = function(i, cb) Falso.cb.volta[#Falso.cb.volta + 1] = cb end,
  onCarJumped = function(i, cb) Falso.cb.salto[#Falso.cb.salto + 1] = cb end,
  onSessionStart = function(cb) Falso.cb.sessao[#Falso.cb.sessao + 1] = cb end,
  onRelease = function(cb) Falso.cb.release[#Falso.cb.release + 1] = cb end,
  ControlButton = function(id)
    local b = setmetatable({ id = id }, Botao)
    Falso.botoes[id] = b
    return b
  end,
  getSetupSpinners = function()
    return {
      { name = 'WING_1', label = 'Asa traseira', value = 4, min = 0, max = 10, step = 1, units = '', readOnly = false },
      { name = 'PRESSURE_LF', label = 'Pressão DE', value = 26, min = 20, max = 35, step = 1, units = 'psi' },
    }
  end,
  getCarSetupState = function() return 'ok', nil end,
  INIConfig = {
    load = function(caminho) return parseIni(lerArquivo(caminho)) end,
    currentSetup = function()
      return { filename = 'C:/setups/meu_setup.ini',
               serialize = function() return '[WING_1]\nVALUE=4\n' end }
    end,
  },
}

local function nada() end
-- textos desenhados nas janelas (para os testes conferirem)
Falso.textos = {}
local function guardar(t) if type(t) == 'string' then Falso.textos[#Falso.textos + 1] = t end end
_G.ui = setmetatable({
  Font = { Huge = 7, Title = 6, Main = 4 },
  Icons = { Confirm = 'confirm', Warning = 'warning' },
  availableSpaceX = function() return 300 end,
  button = function() return false end,
  text = guardar, textWrapped = guardar, textColored = guardar,
}, { __index = function() return nada end })

-- web.get vai para uma função Python (PY.webGet) que imita o servidor do PC
Falso.pedidosWeb = {}
_G.web = {
  timeouts = function() end,
  get = function(url, cb)
    Falso.pedidosWeb[#Falso.pedidosWeb + 1] = url
    depois(function()
      local status, corpo = PY.webGet(url)
      if status then cb(nil, { status = status, body = corpo, headers = {} }) else cb('sem conexão', nil) end
    end)
  end,
}

_G.script = {}

-- Global que não existe dá erro (pega nome digitado errado no app).
-- __dirname é opcional no CSP e pode faltar.
local OPCIONAIS = { __dirname = true, jit = true }
setmetatable(_G, {
  __index = function(_, k)
    if OPCIONAIS[k] then return nil end
    error('variável global inexistente: ' .. tostring(k), 2)
  end,
  __newindex = function(t, k, v)
    if k ~= 'Sim' and k ~= 'PY' then
      error('o app tentou criar a variável global ' .. tostring(k), 2)
    end
    rawset(t, k, v)
  end,
})

return Falso
