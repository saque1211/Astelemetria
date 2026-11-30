-- Astelemetria: configuração (limites de detecção e meta de voltas).
--
-- Os valores padrão moram aqui. O arquivo que você edita fica em
-- Documentos\Assetto Corsa\Astelemetria\config\astelemetria.ini e é criado na
-- primeira vez que o app abre (cópia de config_padrao.ini). O servidor Python
-- vai ler o mesmo arquivo nas próximas fases.

local M = {}

-- { seção, chave, padrão, mínimo, máximo }
M.CAMPOS = {
  { 'VOLTAS', 'META_INICIAL', 5, 1, 50 },
  { 'VOLTAS', 'EXTRA_POR_TOQUE', 3, 1, 20 },

  { 'GRAVACAO', 'AMOSTRAS_POR_SEGUNDO', 60, 10, 120 },
  { 'GRAVACAO', 'ZIP_A_CADA_VOLTAS', 3, 1, 50 },
  { 'GRAVACAO', 'VOLTA_MAX_MINUTOS', 20, 2, 120 },

  { 'VALIDADE', 'RODAS_FORA_MAX', 2, 0, 3 },
  { 'VALIDADE', 'CORTE_MIN_SEGUNDOS', 0.1, 0, 5 },
  { 'VALIDADE', 'RODADA_ANGULO_GRAUS', 75, 20, 180 },
  { 'VALIDADE', 'RODADA_VEL_MIN_KMH', 30, 0, 400 },
  { 'VALIDADE', 'RODADA_MIN_SEGUNDOS', 0.15, 0, 5 },
  { 'VALIDADE', 'BATIDA_VEL_MIN_KMH', 25, 0, 400 },
  { 'VALIDADE', 'BATIDA_PROFUNDIDADE_MIN', 0, 0, 10 },
  { 'VALIDADE', 'PARADO_NO_BOX_KMH', 3, 0, 50 },
  { 'VALIDADE', 'ESPERA_DADOS_AC_SEGUNDOS', 0.5, 0, 5 },

  { 'SERVIDOR', 'PORTA', 8650, 1024, 65535 },
}

-- Monta a tabela de configuração.
-- `ler(secao, chave, padrao)` devolve o valor do arquivo (ou nil); pode ser nil.
-- Devolve a config (tabela plana por chave, mais `.secoes` para salvar no
-- arquivo da sessão) e a lista de avisos (valores fora da faixa, etc.).
function M.montar(ler)
  local cfg = { secoes = {} }
  local avisos = {}
  for _, c in ipairs(M.CAMPOS) do
    local secao, chave, padrao, minimo, maximo = c[1], c[2], c[3], c[4], c[5]
    local v = padrao
    if ler then
      local ok, lido = pcall(ler, secao, chave, padrao)
      if ok and lido ~= nil then
        local n = tonumber(lido)
        if n == nil then
          avisos[#avisos + 1] = string.format('%s/%s = "%s" não é número; usando %s',
            secao, chave, tostring(lido), tostring(padrao))
        else
          v = n
        end
      elseif not ok then
        avisos[#avisos + 1] = string.format('erro lendo %s/%s: %s', secao, chave, tostring(lido))
      end
    end
    if v < minimo or v > maximo then
      local ajustado = math.max(minimo, math.min(maximo, v))
      avisos[#avisos + 1] = string.format('%s/%s = %s fora da faixa %s..%s; usando %s',
        secao, chave, tostring(v), tostring(minimo), tostring(maximo), tostring(ajustado))
      v = ajustado
    end
    cfg[chave] = v
    cfg.secoes[secao] = cfg.secoes[secao] or {}
    cfg.secoes[secao][chave] = v
  end
  return cfg, avisos
end

return M
