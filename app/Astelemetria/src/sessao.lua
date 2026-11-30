-- Astelemetria: arquivo da sessão.
--
-- Como fica no disco (pasta Documentos\Assetto Corsa\Astelemetria\sessoes):
--
--   <id>.zip                  <- O ARQUIVO DA SESSÃO (um por sessão)
--     sessao.json             carro, pista, stints, setup, voltas e motivos
--     voltas/volta_001.csv    telemetria de cada volta, ~60 linhas por segundo
--     voltas/volta_002.csv
--   _parcial/<id>/...         as mesmas coisas soltas, enquanto a sessão roda
--
-- Por quê: o CSP não deixa app Lua acrescentar no fim de um arquivo, só salvar
-- o arquivo inteiro. Então cada volta é salva em segundo plano como um CSV
-- (_parcial), e o .zip é montado de novo a cada ZIP_A_CADA_VOLTAS voltas e
-- quando o carro para no box. Se o jogo fechar ou travar, na próxima vez que o
-- app abrir ele monta o .zip que faltou e só então apaga as sobras do _parcial.

local Json = require('src/json')
local Log = require('src/log')

local S = {}
S.__index = S

local function chamar(f, ...)
  if not f then return false, 'função ausente' end
  return pcall(f, ...)
end

-- host: { save, saveAsync, load, createFileDir, createZipAsync, scanZip,
--         scanDir, deleteFile, fileExists }
function S.nova(host, pastaBase, id, meta, cfg)
  local self = setmetatable({}, S)
  self.host = host
  self.cfg = cfg
  self.id = id
  self.meta = meta
  self.pastaSessoes = pastaBase .. '/sessoes'
  self.pastaParcial = self.pastaSessoes .. '/_parcial/' .. id
  self.caminhoZip = self.pastaSessoes .. '/' .. id .. '.zip'
  self.nomeZip = id .. '.zip'
  self.voltasSalvas = {}
  self.salvandoVoltas = 0
  self.voltasDesdeZip = 0
  self.zipOcupado = false
  self.zipSujo = false
  self.zipPronto = false
  self.zipVoltas = 0
  self.metaOcupado = false
  self.metaSujo = false
  self.avisouSemZip = false
  chamar(host.createFileDir, self.pastaParcial .. '/voltas/x.csv')
  self:salvarMeta()
  return self
end

function S:_textoMeta()
  self.meta.atualizado_em = os.date('%Y-%m-%d %H:%M:%S')
  return Json.encode(self.meta)
end

-- Salva o sessao.json solto (pequeno). Nunca duas gravações ao mesmo tempo.
function S:salvarMeta(agoraMesmo)
  local host = self.host
  local caminho = self.pastaParcial .. '/sessao.json'
  if agoraMesmo or not host.saveAsync then
    local ok, err = chamar(host.save, caminho, self:_textoMeta())
    if not ok then Log.erro('não consegui salvar', caminho, err) end
    return
  end
  if self.metaOcupado then
    self.metaSujo = true
    return
  end
  self.metaOcupado = true
  local ok, err = chamar(host.saveAsync, caminho, self:_textoMeta(), function(e)
    self.metaOcupado = false
    if e then Log.erro('não consegui salvar sessao.json:', e) end
    if self.metaSujo then
      self.metaSujo = false
      self:salvarMeta()
    end
  end)
  if not ok then
    self.metaOcupado = false
    Log.erro('não consegui salvar sessao.json:', err)
  end
end

-- Grava o CSV de uma volta em segundo plano.
function S:salvarVolta(v, linhas, cabecalho)
  if not linhas or #linhas == 0 then return end
  local host = self.host
  local nome = string.format('voltas/volta_%03d.csv', v.numero)
  local caminho = self.pastaParcial .. '/' .. nome
  local texto = cabecalho .. '\n' .. table.concat(linhas, '\n') .. '\n'
  v.linhas_csv = #linhas

  local function terminou(err)
    self.salvandoVoltas = self.salvandoVoltas - 1
    if err then
      v.erro_arquivo = tostring(err)
      Log.erro('não consegui salvar', nome, err)
    else
      v.arquivo = nome
      self.voltasSalvas[#self.voltasSalvas + 1] = { nome = nome, caminho = caminho }
      self.voltasDesdeZip = self.voltasDesdeZip + 1
    end
    self:salvarMeta()
    if self.salvandoVoltas == 0 and (self.zipSujo or self.voltasDesdeZip >= self.cfg.ZIP_A_CADA_VOLTAS) then
      self.zipSujo = false
      self:montarZip()
    end
  end

  self.salvandoVoltas = self.salvandoVoltas + 1
  chamar(host.createFileDir, caminho)
  if host.saveAsync then
    local ok, err = chamar(host.saveAsync, caminho, texto, terminou)
    if not ok then terminou(err or 'falha no saveAsync') end
  else
    local ok, err = chamar(host.save, caminho, texto)
    terminou((not ok) and (err or 'falha no save') or nil)
  end
end

-- Monta o .zip da sessão com o que já foi salvo.
function S:montarZip()
  local host = self.host
  if not host.createZipAsync then
    if not self.avisouSemZip then
      self.avisouSemZip = true
      Log.aviso('seu CSP não tem io.createZipAsync: a sessão fica só na pasta', self.pastaParcial)
    end
    return
  end
  if self.zipOcupado or self.salvandoVoltas > 0 then
    self.zipSujo = true
    return
  end
  self.zipOcupado = true
  self.voltasDesdeZip = 0
  local arquivos = { ['sessao.json'] = { data = self:_textoMeta() } }
  for _, f in ipairs(self.voltasSalvas) do
    arquivos[f.nome] = { filename = f.caminho }
  end
  local qtd = #self.voltasSalvas

  local function fim(err)
    self.zipOcupado = false
    if err then
      Log.erro('não consegui montar', self.nomeZip, err)
    else
      self.zipPronto = true
      self.zipVoltas = qtd
      Log.info(string.format('arquivo da sessão atualizado: %s (%d voltas)', self.nomeZip, qtd))
    end
    if self.zipSujo and self.salvandoVoltas == 0 then
      self.zipSujo = false
      self:montarZip()
    end
  end

  local ok, err = chamar(host.createZipAsync, nil, arquivos, function(e, dados)
    if e or type(dados) ~= 'string' or #dados == 0 then
      fim(e or 'zip vazio')
      return
    end
    if host.saveAsync then
      local ok2, err2 = chamar(host.saveAsync, self.caminhoZip, dados, fim)
      if not ok2 then fim(err2) end
    else
      local ok2, err2 = chamar(host.save, self.caminhoZip, dados)
      fim((not ok2) and err2 or nil)
    end
  end)
  if not ok then fim(err) end
end

-- Fim da sessão: marca como encerrada e monta o .zip final.
function S:encerrar(agoraMesmo)
  self.meta.encerrada = true
  self:salvarMeta(agoraMesmo)
  self:montarZip()
end

---------------------------------------------------------------------------
-- Limpeza e recuperação de sessões antigas (roda ao abrir o app)

local function listar(host, pasta, mascara)
  local ok, lista = chamar(host.scanDir, pasta, mascara)
  if ok and type(lista) == 'table' then return lista end
  return {}
end

local function zipTemTudo(host, caminhoZip, nomesCsv)
  local ok, entradas = chamar(host.scanZip, caminhoZip)
  if not ok or type(entradas) ~= 'table' then return false end
  local tem = {}
  for _, e in ipairs(entradas) do tem[tostring(e):gsub('\\', '/')] = true end
  if not tem['sessao.json'] then return false end
  for _, n in ipairs(nomesCsv) do
    if not tem['voltas/' .. n] then return false end
  end
  return true
end

local function apagarParcial(host, pasta, nomesCsv)
  for _, n in ipairs(nomesCsv) do chamar(host.deleteFile, pasta .. '/voltas/' .. n) end
  chamar(host.deleteFile, pasta .. '/sessao.json')
end

-- Para cada sessão antiga em _parcial: se o .zip já tem tudo, apaga as sobras;
-- senão, monta o .zip com o que sobrou (sessão que fechou sem terminar).
function S.recuperarAntigas(host, pastaBase, idAtual)
  local base = pastaBase .. '/sessoes'
  local parcial = base .. '/_parcial'
  local fila = {}
  for _, nome in ipairs(listar(host, parcial, '*')) do
    if nome ~= idAtual and nome ~= '.' and nome ~= '..' then fila[#fila + 1] = nome end
  end

  local function proxima()
    local id = table.remove(fila, 1)
    if not id then return end
    local pasta = parcial .. '/' .. id
    local csvs = listar(host, pasta .. '/voltas', '*.csv')
    table.sort(csvs)
    local temMeta = select(2, chamar(host.fileExists, pasta .. '/sessao.json')) == true
    if #csvs == 0 and not temMeta then return proxima() end
    local zip = base .. '/' .. id .. '.zip'

    if select(2, chamar(host.fileExists, zip)) == true and zipTemTudo(host, zip, csvs) then
      apagarParcial(host, pasta, csvs)
      Log.info('sobras de sessão antiga apagadas (o .zip já tem tudo):', id)
      return proxima()
    end
    if not host.createZipAsync then return end

    local arquivos = {}
    if temMeta then arquivos['sessao.json'] = { filename = pasta .. '/sessao.json' } end
    for _, n in ipairs(csvs) do arquivos['voltas/' .. n] = { filename = pasta .. '/voltas/' .. n } end
    Log.info(string.format('montando o .zip que faltou da sessão %s (%d voltas)', id, #csvs))
    local ok, err = chamar(host.createZipAsync, nil, arquivos, function(e, dados)
      if e or type(dados) ~= 'string' or #dados == 0 then
        Log.erro('não consegui recuperar a sessão', id, e or 'zip vazio')
        return proxima()
      end
      chamar(host.saveAsync, zip, dados, function(e2)
        if e2 then
          Log.erro('não consegui salvar o .zip recuperado', id, e2)
        elseif zipTemTudo(host, zip, csvs) then
          apagarParcial(host, pasta, csvs)
          Log.info('sessão recuperada:', id .. '.zip')
        end
        proxima()
      end)
    end)
    if not ok then
      Log.erro('não consegui recuperar a sessão', id, err)
      proxima()
    end
  end

  proxima()
end

return S
