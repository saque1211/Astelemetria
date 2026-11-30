-- Simulador simples de pista para os testes: um carro dando voltas num círculo,
-- com pit lane, box, corte, rodada, batida e teleporte. Roda tudo dentro do
-- Lua para ser rápido; o Python só dá as ordens.

local Sim = {}
_G.Sim = Sim

local car = Falso.carro
local PIT_ENTRADA, BOX, PIT_SAIDA = 0.93, 0.98, 0.05
local VEL_PISTA, VEL_PIT = 160, 60

Sim.modo = 'box'          -- box | saindo | pista | entrando
Sim.querEntrar = false
Sim.incidentes = {}       -- { tipo, em (spline), dur (s), acValida (bool) }
Sim.callbackAtrasado = false   -- true: ac.onLapCompleted chega 2 quadros depois
Sim.tempo = 0
local pendentesCb = {}

local function disparaVolta(tempo, valida)
  for _, cb in ipairs(Falso.cb.volta) do cb(0, tempo, valida, valida and 0 or 1, car.lapCount, {}, 0) end
end

local function aplicaIncidentes(dt)
  car.wheelsOutside, car.collisionDepth = 0, 0
  local v = car.speedKmh / 3.6
  car.localVelocity.x, car.localVelocity.z = 0, v
  for _, inc in ipairs(Sim.incidentes) do
    if not inc.feito and car.splinePosition >= inc.em and Sim.modo == 'pista' then
      inc.ativo = inc.ativo or 0
      inc.ativo = inc.ativo + dt
      if inc.ativo <= inc.dur then
        if inc.tipo == 'corte' then
          car.wheelsOutside = 4
          if not inc.acValida then car.isLapValid = false end
        elseif inc.tipo == 'rodada' then
          local a = math.rad(120)
          car.localVelocity.x, car.localVelocity.z = v * math.sin(a), v * math.cos(a)
        elseif inc.tipo == 'batida' then
          car.collisionDepth = 0.05
        end
      else
        inc.feito = true
      end
    end
  end
end

function Sim.passo(dt)
  Sim.tempo = Sim.tempo + dt
  local L = Falso.sim.trackLengthM
  local s = car.splinePosition

  if Sim.modo == 'box' then
    car.speedKmh, car.isInPit, car.isInPitlane = 0, true, true
  else
    if Sim.modo == 'saindo' or Sim.modo == 'entrando' then car.speedKmh = VEL_PIT else car.speedKmh = VEL_PISTA end
    car.isInPit = false
    local ns = s + (car.speedKmh / 3.6) * dt / L
    if Sim.modo == 'pista' and Sim.querEntrar and s < PIT_ENTRADA and ns >= PIT_ENTRADA then
      Sim.modo, Sim.querEntrar = 'entrando', false
    end
    if Sim.modo == 'entrando' and s < BOX and ns >= BOX then
      ns = BOX
      Sim.modo = 'box'
      car.speedKmh, car.isInPit = 0, true
    end
    car.lapTimeMs = car.lapTimeMs + dt * 1000
    if ns >= 1 then
      ns = ns - 1
      car.lapCount = car.lapCount + 1
      car.previousLapTimeMs = math.floor(car.lapTimeMs)
      car.isLastLapValid = car.isLapValid
      local tempo, valida = car.previousLapTimeMs, car.isLapValid
      car.lapTimeMs, car.isLapValid = 0, true
      for _, inc in ipairs(Sim.incidentes) do
        if inc.feito then inc.remover = true end
      end
      local resto = {}
      for _, inc in ipairs(Sim.incidentes) do if not inc.remover then resto[#resto + 1] = inc end end
      Sim.incidentes = resto
      if Sim.callbackAtrasado then
        pendentesCb[#pendentesCb + 1] = { quadros = 2, tempo = tempo, valida = valida }
      else
        disparaVolta(tempo, valida)
      end
    end
    if Sim.modo == 'saindo' and ns >= PIT_SAIDA and ns < 0.5 then Sim.modo = 'pista' end
    car.splinePosition = ns
    car.isInPitlane = (Sim.modo == 'saindo' or Sim.modo == 'entrando')
  end

  aplicaIncidentes(dt)
  local ang = car.splinePosition * 2 * math.pi
  local R = L / (2 * math.pi)
  car.position.x, car.position.z = R * math.cos(ang), R * math.sin(ang)
  car.gas = Sim.modo == 'pista' and 0.9 or 0.2
  car.rpm = 3000 + car.speedKmh * 30
  car.gear = car.speedKmh > 100 and 5 or 2
  car.acceleration.x = (car.speedKmh / 3.6) ^ 2 / R / 9.81

  local novos = {}
  for _, p in ipairs(pendentesCb) do
    p.quadros = p.quadros - 1
    if p.quadros <= 0 then disparaVolta(p.tempo, p.valida) else novos[#novos + 1] = p end
  end
  pendentesCb = novos
end

-- Roda `segundos` de jogo a `fps` quadros por segundo.
function Sim.rodar(segundos, fps)
  local dt = 1 / (fps or 120)
  local n = math.floor(segundos / dt + 0.5)
  for _ = 1, n do
    Sim.passo(dt)
    script.update(dt)
    Falso.processar()
  end
end

-- Roda até o carro completar `voltas` passagens pela linha (ou parar no box).
function Sim.ate(voltas, fps)
  local alvo = car.lapCount + voltas
  local limite = 0
  while car.lapCount < alvo and limite < 3600 * 120 do
    Sim.rodar(0.5, fps)
    limite = limite + 60
    if Sim.modo == 'box' then break end
  end
  -- o app espera ~0,5 s pelos dados do AC depois da linha antes de contar
  Sim.rodar(1, fps)
end

function Sim.sair() Sim.modo = 'saindo' end
function Sim.entrar() Sim.querEntrar = true end
function Sim.incidente(tipo, em, dur, acValida)
  Sim.incidentes[#Sim.incidentes + 1] = { tipo = tipo, em = em, dur = dur or 0.5, acValida = acValida }
end
function Sim.teleporteBox()
  Sim.modo = 'box'
  car.splinePosition, car.lapTimeMs, car.speedKmh = BOX, 0, 0
  car.isInPit, car.isInPitlane = true, true
  for _, cb in ipairs(Falso.cb.salto) do cb(0) end
end
function Sim.apertar(id)
  local b = Falso.botoes[id]
  assert(b and b.cb, 'botão não registrado: ' .. tostring(id))
  b.cb()
end
function Sim.reiniciarSessao()
  car.lapCount, car.lapTimeMs, car.splinePosition = 0, 0, BOX
  Sim.modo = 'box'
  car.isInPit, car.isInPitlane, car.speedKmh = true, true, 0
  for _, cb in ipairs(Falso.cb.sessao) do cb(0, true) end
end
function Sim.fecharJogo()
  for _, cb in ipairs(Falso.cb.release) do cb() end
  for _ = 1, 10 do Falso.processar() end
end

return Sim
