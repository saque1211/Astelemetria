-- Astelemetria: núcleo da gravação (stints, voltas e regras de validade).
--
-- Não conversa com o CSP: recebe um "estado" simples a cada amostra e avisa
-- quem estiver de fora por funções em `saida`. Assim dá para testar no PC sem
-- abrir o jogo.
--
-- Termos:
--   stint  = da saída do box até parar no box de novo. Cada stint tem a sua
--            meta de voltas (começa em META_INICIAL, +EXTRA_POR_TOQUE no botão).
--   volta  = trecho entre duas passagens pela linha de chegada. Também fecha
--            volta incompleta quando o carro para no box, tem reset/teleporte
--            ou a sessão acaba.
--
-- Estado esperado em `tick(e, fazerLinha)`:
--   e.t            tempo de gravação em segundos (não anda com o jogo pausado)
--   e.lapCount     voltas completadas (AC)
--   e.lapTimeMs    tempo da volta atual (AC)
--   e.previousLapTimeMs, e.isLastLapValid  dados da volta anterior (AC)
--   e.isLapValid   AC ainda considera a volta atual válida
--   e.spline       posição na volta (0 a 1)
--   e.compPista    comprimento da pista em metros (0 se desconhecido)
--   e.vel          velocidade em km/h
--   e.noPitlane    carro no pit lane
--   e.noBox        carro no box (vaga do pit)
--   e.rodasFora    rodas fora da pista
--   e.colisao      profundidade de colisão (CSP), > 0 durante contato
--   e.beta         ângulo entre a direção do carro e a direção em que ele anda,
--                  em graus (0 = andando reto, 90 = de lado, 180 = de ré)

local N = {}
N.__index = N

N.MOTIVOS = {
  saida_box = 'saída do box',
  entrada_box = 'entrada no box',
  invalida_ac = 'AC invalidou a volta',
  corte = 'cortou a pista',
  rodada = 'rodada',
  batida = 'batida',
  reset = 'reset/teleporte',
  incompleta = 'volta incompleta',
  sem_tempo = 'sem tempo de volta',
}

local MAX_EVENTOS_POR_VOLTA = 60

local function arred(v, casas)
  if type(v) ~= 'number' or v ~= v then return nil end
  local m = 10 ^ (casas or 0)
  return math.floor(v * m + 0.5) / m
end

function N.novo(cfg, saida)
  local self = setmetatable({}, N)
  self.cfg = cfg
  self.saida = saida or {}
  self.stints = {}
  self.voltas = {}          -- resumo das voltas emitidas (sem as linhas)
  self.stint = nil          -- stint em andamento
  self.volta = nil          -- volta em andamento
  self.pendente = nil       -- volta que cruzou a linha e espera os dados do AC
  self.infoAC = nil         -- dados de ac.onLapCompleted que chegaram antes
  self.extraPendente = 0    -- +3 apertado no box vale para o próximo stint
  self.ultimoLapCount = nil
  self.ultimoE = nil
  self.ultimaVolta = nil
  self.entrandoNoBox = false
  self.seq = 0
  self.ep = {}              -- episódios de corte/rodada/batida em andamento
  self.maxLinhas = math.floor(cfg.VOLTA_MAX_MINUTOS * 60 * cfg.AMOSTRAS_POR_SEGUNDO)
  return self
end

function N:_avisar(nome, ...)
  local f = self.saida[nome]
  if f then f(...) end
end

---------------------------------------------------------------------------
-- Stints

function N:_iniciarStint(e)
  local cfg = self.cfg
  local s = {
    numero = #self.stints + 1,
    meta = cfg.META_INICIAL + self.extraPendente,
    contadas = 0,
    voltas = {},
    alertado = false,
    inicio_t = arred(e.t, 3),
  }
  self.extraPendente = 0
  self.stints[#self.stints + 1] = s
  self.stint = s
  self.ep = {}
  self:_avisar('stintIniciado', s, e)
end

function N:_fecharStint(e)
  self:_emitirPendente(true)
  local s = self.stint
  if not s then return end
  s.fim_t = arred(e and e.t, 3)
  self.stint = nil
  self:_avisar('stintFechado', s, e)
end

---------------------------------------------------------------------------
-- Voltas

function N:_abrirVolta(e, inteira)
  self.volta = {
    stint = self.stint and self.stint.numero or nil,
    inteira = inteira,
    linhas = {},
    amostras = 0,
    eventos = {},
    inicio_t = arred(e.t, 3),
    inicio_spline = arred(e.spline, 4),
    -- volta que começa no pit lane logo depois de uma volta que entrou nele:
    -- ainda é o caminho até o box, não uma saída
    continuaEntrada = self.entrandoNoBox and e.noPitlane or false,
  }
end

function N:_evento(tipo, e, detalhe)
  local v = self.volta
  if not v or #v.eventos >= MAX_EVENTOS_POR_VOLTA then return nil end
  local ev = {
    tipo = tipo,
    t_ms = arred(e.lapTimeMs, 0),
    spline = arred(e.spline, 4),
    dist_m = (e.compPista and e.compPista > 0) and arred(e.spline * e.compPista, 1) or nil,
    vel_kmh = arred(e.vel, 1),
    detalhe = detalhe,
  }
  v.eventos[#v.eventos + 1] = ev
  self:_avisar('evento', ev, v)
  return ev
end

-- Marca na volta tudo o que importa para decidir se ela conta.
function N:_observar(e)
  local v, cfg, ep = self.volta, self.cfg, self.ep
  v.amostras = v.amostras + 1
  v.ultimo_t_ms = e.lapTimeMs
  v.fim_spline = arred(e.spline, 4)

  -- pit lane: no começo da volta = saída do box; depois de ter andado na pista = entrada
  if e.noPitlane then
    if v.amostras == 1 or v.soPit then
      v.pitInicio = true
      v.soPit = true
    elseif v.andouNaPista then
      v.pitDepois = true
    end
  else
    v.soPit = false
    v.andouNaPista = true
  end

  if e.isLapValid == false then v.invalidaAC = true end

  -- corte: mais rodas fora do que o permitido por um tempinho
  if (e.rodasFora or 0) > cfg.RODAS_FORA_MAX then
    ep.corteDesde = ep.corteDesde or e.t
    if not ep.emCorte and e.t - ep.corteDesde >= cfg.CORTE_MIN_SEGUNDOS then
      ep.emCorte = true
      self:_evento('corte', e, { rodas_fora = e.rodasFora })
    end
  else
    ep.corteDesde, ep.emCorte = nil, false
  end

  -- rodada: carro muito de lado (ou de ré) andando rápido
  local beta = e.beta or 0
  if e.vel >= cfg.RODADA_VEL_MIN_KMH and beta >= cfg.RODADA_ANGULO_GRAUS then
    ep.rodadaDesde = ep.rodadaDesde or e.t
    if not ep.emRodada and e.t - ep.rodadaDesde >= cfg.RODADA_MIN_SEGUNDOS then
      ep.emRodada = true
      ep.rodadaEv = self:_evento('rodada', e, { angulo_graus = arred(beta, 0) })
    elseif ep.emRodada and ep.rodadaEv and beta > (ep.rodadaEv.detalhe.angulo_graus or 0) then
      ep.rodadaEv.detalhe.angulo_graus = arred(beta, 0)
    end
  else
    ep.rodadaDesde = nil
    if beta < cfg.RODADA_ANGULO_GRAUS * 0.5 then
      ep.emRodada, ep.rodadaEv = false, nil
    end
  end

  -- batida: contato com algo acima de uma velocidade mínima
  local col = e.colisao or 0
  if col > cfg.BATIDA_PROFUNDIDADE_MIN and e.vel >= cfg.BATIDA_VEL_MIN_KMH then
    if not ep.emBatida then
      ep.emBatida = true
      ep.batidaEv = self:_evento('batida', e, { profundidade = arred(col, 4) })
    elseif ep.batidaEv and col > (ep.batidaEv.detalhe.profundidade or 0) then
      ep.batidaEv.detalhe.profundidade = arred(col, 4)
    end
    ep.ultimaColisao = e.t
  elseif ep.emBatida and col <= 0 and e.t - (ep.ultimaColisao or 0) > 1.0 then
    ep.emBatida, ep.batidaEv = false, nil
  end
end

local function temEvento(v, tipo)
  for _, ev in ipairs(v.eventos) do
    if ev.tipo == tipo then return true end
  end
  return false
end

-- Aplica dados de ac.onLapCompleted numa volta.
local function aplicarInfoAC(v, info)
  v.ac = { tempo_ms = info.tempo_ms, valida = info.valida, cortes = info.cortes }
  if info.tempo_ms and info.tempo_ms > 0 then v.tempo_ms = info.tempo_ms end
end

-- `como`: 'linha' (cruzou a linha), 'box', 'reset', 'longa' ou 'sessao'
function N:_fecharVoltaAtual(e, como)
  local v = self.volta
  if not v then return end
  self.volta = nil
  v.fim = como
  self.entrandoNoBox = (e and e.noPitlane and (v.pitDepois or v.continuaEntrada)) and true or false
  if como == 'linha' then
    -- tempo oficial da volta que acabou; se ele estiver muito longe do último
    -- tempo que vimos nesta volta, o AC ainda não atualizou (usa o nosso)
    local prev = e and e.previousLapTimeMs
    local visto = v.ultimo_t_ms
    if type(prev) == 'number' and prev > 0
      and not (type(visto) == 'number' and visto > 0 and math.abs(prev - visto) > 1000) then
      v.tempo_ms = prev
    else
      v.tempo_ms = visto
    end
    if e then v.ultima_valida_ac = e.isLastLapValid end
    if self.infoAC and e and (e.t - self.infoAC.t) <= 1.0 then
      aplicarInfoAC(v, self.infoAC)
    end
    self.infoAC = nil
    -- espera um pouco pelos dados do AC (ac.onLapCompleted) antes de decidir
    self:_emitirPendente(true)
    v.prazo = (e and e.t or 0) + self.cfg.ESPERA_DADOS_AC_SEGUNDOS
    self.pendente = v
  else
    self:_emitirPendente(true)
    self:_emitir(v)
  end
end

function N:_emitirPendente(forcar)
  local v = self.pendente
  if not v then return end
  if forcar or (self.ultimoE and self.ultimoE.t >= v.prazo) then
    self.pendente = nil
    self:_emitir(v)
  end
end

-- Decide se a volta conta, atualiza o contador do stint e manda gravar.
function N:_emitir(v)
  v.prazo = nil
  if v.amostras < 2 then return end   -- nada que valha um arquivo

  local m = {}
  if not v.inteira or v.fim ~= 'linha' then m[#m + 1] = 'incompleta' end
  if v.fim == 'reset' then m[#m + 1] = 'reset' end
  if v.pitInicio and v.continuaEntrada then
    m[#m + 1] = 'entrada_box'
    if v.andouNaPista then m[#m + 1] = 'saida_box' end   -- passou direto pelo pit
  elseif v.pitInicio then
    m[#m + 1] = 'saida_box'
  end
  if v.pitDepois or (v.fim == 'box' and not v.pitInicio) then
    if m[#m] ~= 'entrada_box' then m[#m + 1] = 'entrada_box' end
  end
  local acInvalidou = v.invalidaAC or v.ultima_valida_ac == false
    or (v.ac and (v.ac.valida == false or (v.ac.cortes or 0) > 0))
  if acInvalidou then m[#m + 1] = 'invalida_ac' end
  if temEvento(v, 'corte') then m[#m + 1] = 'corte' end
  if temEvento(v, 'rodada') then m[#m + 1] = 'rodada' end
  if temEvento(v, 'batida') then m[#m + 1] = 'batida' end
  if v.fim == 'linha' and not (type(v.tempo_ms) == 'number' and v.tempo_ms > 0) then
    m[#m + 1] = 'sem_tempo'
  end

  self.seq = self.seq + 1
  v.numero = self.seq
  v.motivos = m
  v.conta = #m == 0
  v.valida_ac = not acInvalidou
  if v.fim ~= 'linha' then v.tempo_ms = nil end

  local s = self.stint
  if s and s.numero == v.stint then
    s.voltas[#s.voltas + 1] = v.numero
    if v.conta then
      s.contadas = s.contadas + 1
      v.contagem = s.contadas
    end
  end

  local linhas = v.linhas
  v.linhas = nil
  v.soPit, v.andouNaPista, v.pitInicio, v.pitDepois, v.invalidaAC = nil, nil, nil, nil, nil
  v.continuaEntrada = nil
  v.ultimo_t_ms, v.ultima_valida_ac = nil, nil
  self.voltas[#self.voltas + 1] = v
  self.ultimaVolta = v
  self:_avisar('voltaFechada', v, linhas)

  if s and v.conta and not s.alertado and s.contadas >= s.meta then
    s.alertado = true
    self:_avisar('alertaBox', s)
  end
end

---------------------------------------------------------------------------
-- Entrada principal

-- Devolve 'reinicio' se o contador de voltas do AC voltou para trás (sessão
-- reiniciada): quem chamou deve encerrar esta sessão e abrir outra.
function N:tick(e, fazerLinha)
  local cfg = self.cfg
  if self.ultimoLapCount ~= nil and e.lapCount < self.ultimoLapCount then
    return 'reinicio'
  end
  self.ultimoE = e
  self:_emitirPendente(false)

  if self.stint == nil then
    if e.noBox then
      self.ultimoLapCount = e.lapCount
      return 'box'
    end
    self:_iniciarStint(e)
  elseif e.noBox and e.vel < cfg.PARADO_NO_BOX_KMH then
    self:_fecharVoltaAtual(e, 'box')
    self:_fecharStint(e)
    self.ultimoLapCount = e.lapCount
    return 'box'
  end

  if self.ultimoLapCount ~= nil and e.lapCount > self.ultimoLapCount then
    self:_fecharVoltaAtual(e, 'linha')
    self:_abrirVolta(e, true)
  elseif self.volta == nil then
    self:_abrirVolta(e, false)
  end
  self.ultimoLapCount = e.lapCount

  self:_observar(e)
  if fazerLinha then
    local v = self.volta
    v.linhas[#v.linhas + 1] = fazerLinha()
    if #v.linhas >= self.maxLinhas then
      self:_fecharVoltaAtual(e, 'longa')
      self:_abrirVolta(e, false)
    end
  end
  return 'gravando'
end

-- Dados de ac.onLapCompleted (podem chegar antes ou depois de o contador mudar).
function N:voltaAC(tempoMs, valida, cortes)
  local info = { tempo_ms = tempoMs, valida = valida, cortes = cortes,
                 t = self.ultimoE and self.ultimoE.t or 0 }
  if self.pendente then
    aplicarInfoAC(self.pendente, info)
  else
    self.infoAC = info
  end
end

-- Reset do carro ou teleporte (ac.onCarJumped).
function N:salto()
  if self.volta then
    self:_fecharVoltaAtual(self.ultimoE, 'reset')
  end
  self.ep = {}
end

-- Botão +3. Devolve a meta nova e se valeu para o stint atual.
function N:maisVoltas()
  local extra = self.cfg.EXTRA_POR_TOQUE
  local s = self.stint
  if s then
    s.meta = s.meta + extra
    if s.contadas < s.meta then s.alertado = false end
    return s.meta, true
  end
  self.extraPendente = self.extraPendente + extra
  return self.cfg.META_INICIAL + self.extraPendente, false
end

-- Fim da sessão (sair do jogo, reiniciar). Fecha o que estiver aberto.
function N:encerrar()
  local e = self.ultimoE
  if self.volta then self:_fecharVoltaAtual(e, 'sessao') end
  self:_emitirPendente(true)
  if self.stint then self:_fecharStint(e) end
end

-- Resumo para a janela do jogo.
function N:painel()
  local s = self.stint
  return {
    gravando = s ~= nil,
    meta = s and s.meta or (self.cfg.META_INICIAL + self.extraPendente),
    contadas = s and s.contadas or 0,
    box = s ~= nil and s.contadas >= s.meta,
    stint = s and s.numero or nil,
    ultima = self.ultimaVolta,
    total = #self.voltas,
  }
end

return N
