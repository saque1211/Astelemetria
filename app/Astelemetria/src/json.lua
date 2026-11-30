-- Astelemetria: gerador de JSON simples e previsível.
--
-- Uso próprio em vez do JSON.stringify do CSP para o arquivo da sessão sair
-- sempre igual (ordem das chaves, tabelas vazias viram [], NaN vira null),
-- e para dar para testar fora do jogo.

local M = {}

local escapes = {
  ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f',
  ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t',
}

local function texto(s)
  s = s:gsub('[%c"\\]', function(c)
    return escapes[c] or string.format('\\u%04x', c:byte())
  end)
  return '"' .. s .. '"'
end

local function numero(n)
  if n ~= n or n == math.huge or n == -math.huge then return 'null' end
  if n == math.floor(n) and math.abs(n) < 1e15 then
    return string.format('%d', n)
  end
  return string.format('%.6g', n)
end

-- Uma tabela é lista se as chaves forem 1..n sem buracos.
local function ehLista(t)
  local n = 0
  for k in pairs(t) do
    if type(k) ~= 'number' or k < 1 or k ~= math.floor(k) then return false end
    n = n + 1
  end
  for i = 1, n do
    if t[i] == nil then return false end
  end
  return true
end

local codificar

local function lista(t, partes)
  partes[#partes + 1] = '['
  for i = 1, #t do
    if i > 1 then partes[#partes + 1] = ',' end
    codificar(t[i], partes)
  end
  partes[#partes + 1] = ']'
end

local function objeto(t, partes)
  local chaves = {}
  for k, v in pairs(t) do
    if type(v) ~= 'function' then chaves[#chaves + 1] = tostring(k) end
  end
  table.sort(chaves)
  partes[#partes + 1] = '{'
  for i, k in ipairs(chaves) do
    if i > 1 then partes[#partes + 1] = ',' end
    partes[#partes + 1] = texto(k)
    partes[#partes + 1] = ':'
    local v = t[k]
    if v == nil then v = t[tonumber(k)] end
    codificar(v, partes)
  end
  partes[#partes + 1] = '}'
end

codificar = function(v, partes)
  local tipo = type(v)
  if tipo == 'nil' then
    partes[#partes + 1] = 'null'
  elseif tipo == 'boolean' then
    partes[#partes + 1] = v and 'true' or 'false'
  elseif tipo == 'number' then
    partes[#partes + 1] = numero(v)
  elseif tipo == 'string' then
    partes[#partes + 1] = texto(v)
  elseif tipo == 'table' then
    if ehLista(v) then lista(v, partes) else objeto(v, partes) end
  else
    partes[#partes + 1] = texto(tostring(v))
  end
end

function M.encode(v)
  local partes = {}
  codificar(v, partes)
  return table.concat(partes)
end

return M
