# Astelemetria: instalador do app no Assetto Corsa.
# Rodado pelo instalar.bat. Acha a pasta do jogo, confere o CSP, copia o app
# e zipa a documentação do CSP (lua-sdk) na Área de Trabalho.
# Com -Atualizar (usado pelo iniciar.bat): só copia o app se ele mudou, sem
# perguntar nada; se o jogo estiver aberto ou a pasta não for achada, pula.
param(
    [string]$AcPath = "",
    [switch]$Atualizar
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$pastaLog = Join-Path $raiz "logs"
New-Item -ItemType Directory -Force -Path $pastaLog | Out-Null
$arquivoLog = Join-Path $pastaLog $(if ($Atualizar) { "atualizar.log" } else { "instalar.log" })
Start-Transcript -Path $arquivoLog -Force | Out-Null
$pastaLocal = Join-Path $env:LOCALAPPDATA "Astelemetria"
$caminhoSalvo = Join-Path $pastaLocal "caminho_ac.txt"

function Escrever([string]$texto, [string]$cor = "Gray") {
    Write-Host $texto -ForegroundColor $cor
}

function Eh-PastaDoAC([string]$pasta) {
    if ([string]::IsNullOrWhiteSpace($pasta)) { return $false }
    return (Test-Path -LiteralPath (Join-Path $pasta "acs.exe"))
}

function App-Mudou([string]$origem, [string]$destino) {
    if (-not (Test-Path -LiteralPath $destino)) { return $true }
    $base = (Get-Item -LiteralPath $origem).FullName.TrimEnd("\")
    foreach ($arq in Get-ChildItem -LiteralPath $base -Recurse -File) {
        $rel = $arq.FullName.Substring($base.Length).TrimStart("\")
        $outro = Join-Path $destino $rel
        if (-not (Test-Path -LiteralPath $outro)) { return $true }
        if ((Get-FileHash -LiteralPath $arq.FullName).Hash -ne (Get-FileHash -LiteralPath $outro).Hash) { return $true }
    }
    return $false
}

function Achar-AC {
    $candidatos = New-Object System.Collections.Generic.List[string]
    try {
        $salvo = Get-Content -LiteralPath $caminhoSalvo -TotalCount 1 -ErrorAction Stop
        if ($salvo) { $candidatos.Add($salvo.Trim()) }
    } catch { }
    $steam = $null
    foreach ($chave in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "HKLM:\SOFTWARE\Valve\Steam")) {
        try {
            $item = Get-ItemProperty -Path $chave -ErrorAction Stop
            if ($item.SteamPath) { $steam = $item.SteamPath; break }
            if ($item.InstallPath) { $steam = $item.InstallPath; break }
        } catch { }
    }
    if ($steam) {
        $steam = $steam -replace "/", "\"
        $candidatos.Add((Join-Path $steam "steamapps\common\assettocorsa"))
        $vdf = Join-Path $steam "steamapps\libraryfolders.vdf"
        if (Test-Path -LiteralPath $vdf) {
            foreach ($linha in Get-Content -LiteralPath $vdf) {
                if ($linha -match '"path"\s+"(.+)"') {
                    $biblioteca = $Matches[1] -replace "\\\\", "\"
                    $candidatos.Add((Join-Path $biblioteca "steamapps\common\assettocorsa"))
                }
            }
        }
    }
    foreach ($letra in @("C", "D", "E", "F", "G")) {
        $candidatos.Add("${letra}:\Program Files (x86)\Steam\steamapps\common\assettocorsa")
        $candidatos.Add("${letra}:\Steam\steamapps\common\assettocorsa")
        $candidatos.Add("${letra}:\SteamLibrary\steamapps\common\assettocorsa")
    }
    foreach ($c in $candidatos) {
        if (Eh-PastaDoAC $c) { return $c }
    }
    return $null
}

try {
    Escrever ""
    Escrever "=== Astelemetria: instalacao ===" "Cyan"
    Escrever ""

    if ($Atualizar) {
        $ac = $AcPath
        if (-not (Eh-PastaDoAC $ac)) { $ac = Achar-AC }
        if (-not (Eh-PastaDoAC $ac)) {
            Escrever "App do jogo: nao achei a pasta do Assetto Corsa; pulei a atualizacao (rode o instalar.bat uma vez)." "Yellow"
            exit 0
        }
        $origem = Join-Path $raiz "app\Astelemetria"
        $destino = Join-Path $ac "apps\lua\Astelemetria"
        if (-not (App-Mudou $origem $destino)) {
            Escrever "App do jogo: ja esta na versao mais nova." "Green"
            exit 0
        }
        if (Get-Process -Name "acs" -ErrorAction SilentlyContinue) {
            Escrever "App do jogo tem versao nova, mas o jogo esta aberto: feche o jogo e rode o iniciar.bat de novo para atualizar." "Yellow"
            exit 0
        }
        if (Test-Path -LiteralPath $destino) { Remove-Item -LiteralPath $destino -Recurse -Force }
        New-Item -ItemType Directory -Force -Path (Join-Path $ac "apps\lua") | Out-Null
        Copy-Item -LiteralPath $origem -Destination (Join-Path $ac "apps\lua") -Recurse -Force
        Escrever "App do jogo atualizado em: $destino" "Green"
        exit 0
    }

    if (Get-Process -Name "acs" -ErrorAction SilentlyContinue) {
        Escrever "O Assetto Corsa esta aberto. Feche o jogo e rode o instalar.bat de novo." "Yellow"
        exit 1
    }

    $ac = $AcPath
    if (-not (Eh-PastaDoAC $ac)) { $ac = Achar-AC }
    while (-not (Eh-PastaDoAC $ac)) {
        Escrever "Nao achei a pasta do Assetto Corsa sozinho." "Yellow"
        Escrever "Na Steam: botao direito no Assetto Corsa > Gerenciar > Ver arquivos locais."
        Escrever "Copie o endereco dessa pasta (a que tem o acs.exe) e cole aqui."
        $ac = (Read-Host "Pasta do Assetto Corsa").Trim('"', ' ')
    }
    Escrever "Assetto Corsa: $ac" "Green"
    New-Item -ItemType Directory -Force -Path $pastaLocal | Out-Null
    Set-Content -LiteralPath $caminhoSalvo -Value $ac -Encoding UTF8

    # CSP instalado? (o Content Manager poe a pasta extension e o dwrite.dll)
    $temCsp = (Test-Path -LiteralPath (Join-Path $ac "extension\config")) -and (Test-Path -LiteralPath (Join-Path $ac "dwrite.dll"))
    if (-not $temCsp) {
        Escrever ""
        Escrever "NAO ACHEI O CUSTOM SHADERS PATCH (CSP)." "Red"
        Escrever "Instale antes de continuar:"
        Escrever "  1. Abra o Content Manager."
        Escrever "  2. Va em Settings > Custom Shaders Patch."
        Escrever "  3. Clique em Install (ou escolha a versao mais nova) e espere terminar."
        Escrever "  4. Rode este instalar.bat de novo."
        exit 1
    }
    Escrever "Custom Shaders Patch: encontrado" "Green"

    # Copia o app (apaga so a versao antiga do proprio Astelemetria)
    $origem = Join-Path $raiz "app\Astelemetria"
    $pastaLua = Join-Path $ac "apps\lua"
    $destino = Join-Path $pastaLua "Astelemetria"
    if (-not (Test-Path -LiteralPath (Join-Path $origem "manifest.ini"))) {
        throw "Nao achei o app em $origem. Rode o instalar.bat de dentro da pasta do Astelemetria."
    }
    New-Item -ItemType Directory -Force -Path $pastaLua | Out-Null
    if (Test-Path -LiteralPath $destino) { Remove-Item -LiteralPath $destino -Recurse -Force }
    Copy-Item -LiteralPath $origem -Destination $pastaLua -Recurse -Force
    Escrever "App copiado para: $destino" "Green"

    # Documentacao do CSP para mandar ao Claude
    $sdk = Join-Path $ac "extension\internal\lua-sdk"
    if (Test-Path -LiteralPath $sdk) {
        $desktop = [Environment]::GetFolderPath("Desktop")
        $zipSdk = Join-Path $desktop "lua-sdk.zip"
        Compress-Archive -Path (Join-Path $sdk "*") -DestinationPath $zipSdk -Force
        Escrever "Documentacao do CSP zipada em: $zipSdk (mande esse arquivo para o Claude)" "Green"
    } else {
        Escrever "Nao achei extension\internal\lua-sdk (documentacao do CSP). Avise o Claude." "Yellow"
    }

    $dados = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Assetto Corsa\Astelemetria"
    Escrever ""
    Escrever "Pronto!" "Cyan"
    Escrever "Seus arquivos (sessoes, log e limites) vao ficar em:"
    Escrever "  $dados"
    Escrever "Agora siga o passo a passo do README para testar no jogo."
    exit 0
} catch {
    Escrever ""
    Escrever "ERRO: $($_.Exception.Message)" "Red"
    Escrever "Mande para o Claude o arquivo: $arquivoLog" "Yellow"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
