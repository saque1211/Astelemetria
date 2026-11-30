-- Astelemetria: colunas gravadas em cada amostra (uma linha do CSV).
--
-- Cada coluna tem nome, descrição, unidade, formato e a função que lê o valor
-- do carro (ac.getCar(0)). Unidade com "?" ainda precisa ser conferida na
-- documentação do CSP da sua pasta extension\internal\lua-sdk.
--
-- Ao abrir, o app testa cada coluna uma vez. Se o seu CSP não tiver o campo,
-- a coluna continua no CSV, mas vazia, e o nome vai para o log e para
-- `colunas_ausentes` no arquivo da sessão.

local M = {}

M.RODAS = {
  { id = 'fl', i = 0, nome = 'dianteira esquerda' },
  { id = 'fr', i = 1, nome = 'dianteira direita' },
  { id = 'rl', i = 2, nome = 'traseira esquerda' },
  { id = 'rr', i = 3, nome = 'traseira direita' },
}

local function b(v) return v and 1 or 0 end

-- ctx: { t = tempo de gravação, compPista = metros }
local lista = {
  { 't_ms', 'tempo desde o início da volta', 'ms', '%.0f', function(c) return c.lapTimeMs end },
  { 't_s', 'tempo de gravação da sessão (sem pausas)', 's', '%.3f', function(_, x) return x.t end },
  { 'dist_m', 'distância desde a linha de chegada', 'm', '%.1f',
    function(c, x) if x.compPista > 0 then return c.splinePosition * x.compPista end end },
  { 'spline', 'posição na volta (0 a 1)', '', '%.5f', function(c) return c.splinePosition end },
  { 'x', 'coordenada X no mundo', 'm', '%.2f', function(c) return c.position.x end },
  { 'y', 'coordenada Y (altura) no mundo', 'm', '%.2f', function(c) return c.position.y end },
  { 'z', 'coordenada Z no mundo', 'm', '%.2f', function(c) return c.position.z end },
  { 'vel_kmh', 'velocidade', 'km/h', '%.2f', function(c) return c.speedKmh end },
  { 'acelerador', 'pedal do acelerador', '0 a 1', '%.3f', function(c) return c.gas end },
  { 'freio', 'pedal do freio', '0 a 1', '%.3f', function(c) return c.brake end },
  { 'volante', 'volante (valor do CSP)', '?', '%.3f', function(c) return c.steer end },
  { 'marcha', 'marcha (valor do CSP)', '?', '%.0f', function(c) return c.gear end },
  { 'rpm', 'rotação do motor', 'rpm', '%.0f', function(c) return c.rpm end },
  { 'g_lat', 'força G lateral', 'G', '%.3f', function(c) return c.acceleration.x end },
  { 'g_lon', 'força G longitudinal', 'G', '%.3f', function(c) return c.acceleration.z end },
  { 'g_vert', 'força G vertical', 'G', '%.3f', function(c) return c.acceleration.y end },
  { 'yaw', 'rotação do carro em torno do eixo vertical (yaw)', 'rad/s?', '%.4f',
    function(c) return c.localAngularVelocity.y end },
  { 'vel_lat', 'velocidade lateral do carro', 'm/s', '%.3f', function(c) return c.localVelocity.x end },
  { 'vel_frente', 'velocidade para a frente do carro', 'm/s', '%.3f', function(c) return c.localVelocity.z end },
  { 'pit', 'onde está: 0 pista, 1 pit lane, 2 box', '', '%.0f',
    function(c) return c.isInPit and 2 or (c.isInPitlane and 1 or 0) end },
  { 'rodas_fora', 'rodas fora da pista', '', '%.0f', function(c) return c.wheelsOutside end },
  { 'colisao', 'profundidade de colisão (CSP)', '?', '%.4f', function(c) return c.collisionDepth end },
  { 'valida_ac', 'AC ainda considera a volta válida', '1/0', '%.0f', function(c) return b(c.isLapValid) end },
}

local function roda(i, campo)
  return function(c) return c.wheels[i][campo] end
end

for _, r in ipairs(M.RODAS) do
  local i, s, nome = r.i, '_' .. r.id, r.nome
  lista[#lista + 1] = { 'slip_ang' .. s, 'ângulo de escorregamento, ' .. nome, 'graus?', '%.3f', roda(i, 'slipAngle') }
  lista[#lista + 1] = { 'slip_ratio' .. s, 'taxa de escorregamento, ' .. nome, '', '%.4f', roda(i, 'slipRatio') }
  lista[#lista + 1] = { 'temp_in' .. s, 'temperatura do pneu lado de dentro, ' .. nome, '°C', '%.1f', roda(i, 'tyreInsideTemperature') }
  lista[#lista + 1] = { 'temp_meio' .. s, 'temperatura do pneu no meio, ' .. nome, '°C', '%.1f', roda(i, 'tyreMiddleTemperature') }
  lista[#lista + 1] = { 'temp_out' .. s, 'temperatura do pneu lado de fora, ' .. nome, '°C', '%.1f', roda(i, 'tyreOutsideTemperature') }
  lista[#lista + 1] = { 'pressao' .. s, 'pressão do pneu, ' .. nome, 'psi', '%.2f', roda(i, 'tyrePressure') }
  lista[#lista + 1] = { 'susp' .. s, 'curso da suspensão, ' .. nome, 'm', '%.4f', roda(i, 'suspensionTravel') }
end

M.LISTA = lista

-- Testa cada coluna com o carro de verdade e monta o formatador de linha.
-- Devolve um objeto com:
--   .cabecalho     texto da primeira linha do CSV
--   .ausentes      nomes das colunas que não deu para ler
--   .descricao     lista {nome, descricao, unidade} para o arquivo da sessão
--   :linha(carro, ctx)  texto de uma linha do CSV
function M.preparar(carro, ctx, separador)
  separador = separador or ','
  local leitores, formatos, nomes, ausentes, descricao = {}, {}, {}, {}, {}
  for _, col in ipairs(lista) do
    local nome, desc, unidade, fmt, ler = col[1], col[2], col[3], col[4], col[5]
    local ok, v = pcall(ler, carro, ctx)
    -- dist_m depende do comprimento da pista; vazio no começo não quer dizer ausente
    local presente = ok and (type(v) == 'number' or type(v) == 'boolean' or (v == nil and nome == 'dist_m'))
    nomes[#nomes + 1] = nome
    descricao[#descricao + 1] = { nome = nome, descricao = desc, unidade = unidade }
    if presente then
      leitores[#leitores + 1] = ler
      formatos[#formatos + 1] = fmt
    else
      leitores[#leitores + 1] = false
      formatos[#formatos + 1] = '%s'
      ausentes[#ausentes + 1] = nome
    end
  end

  local n = #leitores
  local partes = {}

  local obj = {
    cabecalho = table.concat(nomes, separador),
    ausentes = ausentes,
    descricao = descricao,
    separador = separador,
    total = n,
  }

  local function formatar(i, v)
    local tv = type(v)
    if tv == 'number' then
      if v == v then return string.format(formatos[i], v) end
    elseif tv == 'boolean' then
      return v and '1' or '0'
    end
    return ''
  end

  -- Leitura rápida, sem pcall por campo (já testado acima). Quem chama deve
  -- usar pcall nela e cair em linhaSegura se der erro.
  function obj.linha(_, c, x)
    for i = 1, n do
      local ler = leitores[i]
      partes[i] = ler and formatar(i, ler(c, x)) or ''
    end
    return table.concat(partes, separador, 1, n)
  end

  -- Versão lenta: protege cada campo.
  function obj.linhaSegura(_, c, x)
    for i = 1, n do
      local ler = leitores[i]
      local txt = ''
      if ler then
        local ok, v = pcall(ler, c, x)
        if ok then txt = formatar(i, v) end
      end
      partes[i] = txt
    end
    return table.concat(partes, separador, 1, n)
  end

  return obj
end

return M
