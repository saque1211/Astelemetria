-- Astelemetria: log de erros e avisos num arquivo que dá para copiar e mandar.
--
-- O CSP não deixa app Lua acrescentar texto no fim de um arquivo (só salvar o
-- arquivo inteiro). Então o log fica na memória (últimas linhas) e é salvo
-- inteiro, em segundo plano, no máximo a cada 2 segundos.
-- Arquivo: Documentos\Assetto Corsa\Astelemetria\logs\astelemetria_lua.log
-- Tudo também vai para o log do CSP (Documentos\Assetto Corsa\logs\custom_shaders_patch.log).

local M = {}

local MAX_LINHAS = 3000
local MANTER_DA_EXECUCAO_ANTERIOR = 800
local INTERVALO_SALVAR = 2.0

local linhas = {}
local caminho = nil
local host = nil
local sujo = false
local salvando = false
local relogio = 0
local ultimoSalvo = -1e9
local repetidas = {}   -- mensagem -> último horário (para não lotar o log)
M.erros = 0
M.avisos = 0

local function agora()
  return os.date('%Y-%m-%d %H:%M:%S')
end

local function adicionar(texto)
  linhas[#linhas + 1] = texto
  if #linhas > MAX_LINHAS then
    local novo = {}
    for i = #linhas - MAX_LINHAS + 1, #linhas do novo[#novo + 1] = linhas[i] end
    linhas = novo
  end
  sujo = true
end

-- h: { load = io.load, saveAsync = io.saveAsync, save = io.save,
--      createFileDir = io.createFileDir, acLog = ac.log, acWarn = ac.warn }
function M.iniciar(h, arquivo, cabecalho)
  host, caminho = h, arquivo
  pcall(host.createFileDir, arquivo)
  local ok, antigo = pcall(host.load, arquivo, '')
  if ok and type(antigo) == 'string' and #antigo > 0 then
    local todas = {}
    for l in antigo:gmatch('[^\r\n]+') do todas[#todas + 1] = l end
    for i = math.max(1, #todas - MANTER_DA_EXECUCAO_ANTERIOR + 1), #todas do
      linhas[#linhas + 1] = todas[i]
    end
  end
  adicionar('')
  adicionar('==================== ' .. agora() .. ' — nova execução ====================')
  if cabecalho then adicionar(cabecalho) end
  M.salvar(true)
end

local function escrever(nivel, ...)
  local partes = {}
  for i = 1, select('#', ...) do partes[#partes + 1] = tostring((select(i, ...))) end
  local msg = table.concat(partes, ' ')
  if nivel ~= 'INFO' then
    local ultimo = repetidas[msg]
    if ultimo and relogio - ultimo < 10 then return end
    repetidas[msg] = relogio
  end
  if nivel == 'ERRO' then M.erros = M.erros + 1 elseif nivel == 'AVISO' then M.avisos = M.avisos + 1 end
  adicionar(string.format('%s [%s] %s', agora(), nivel, msg))
  if host then
    local f = (nivel == 'INFO') and host.acLog or host.acWarn
    if f then pcall(f, 'Astelemetria: ' .. msg) end
  end
end

function M.info(...) escrever('INFO', ...) end
function M.aviso(...) escrever('AVISO', ...) end
function M.erro(...) escrever('ERRO', ...) end

function M.texto()
  return table.concat(linhas, '\r\n') .. '\r\n'
end

-- Chamado a cada quadro com o tempo passado.
function M.tick(dt)
  relogio = relogio + (dt or 0)
  if sujo and not salvando and relogio - ultimoSalvo >= INTERVALO_SALVAR then
    M.salvar(false)
  end
end

-- `agoraMesmo`: salva sem esperar (usado ao fechar o jogo).
function M.salvar(agoraMesmo)
  if not host or not caminho then return end
  sujo = false
  ultimoSalvo = relogio
  local texto = M.texto()
  if agoraMesmo or not host.saveAsync then
    pcall(host.save, caminho, texto)
  else
    salvando = true
    local ok = pcall(host.saveAsync, caminho, texto, function(err)
      salvando = false
      if err then sujo = true end
    end)
    if not ok then salvando = false end
  end
end

return M
