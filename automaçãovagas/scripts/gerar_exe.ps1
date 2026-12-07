# Gera "Iniciar Vagas.exe" e "Parar Vagas.exe" na pasta do projeto, a partir de
# scripts\launcher\Lancador.cs, com o compilador C# que vem no Windows (.NET Framework 4).
#   powershell -ExecutionPolicy Bypass -File .\scripts\gerar_exe.ps1
$ErrorActionPreference = "Stop"

$Raiz = Split-Path -Parent $PSScriptRoot
$Csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) { $Csc = Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe" }
if (-not (Test-Path $Csc)) { throw "csc.exe nao encontrado (.NET Framework 4)." }

$Fonte = Join-Path $PSScriptRoot "launcher\Lancador.cs"
# Caminho do projeto embutido no exe: ele funciona mesmo se for copiado para outra pasta.
$Caminho = Join-Path $env:TEMP "vagas_caminho_projeto.cs"
$Escapado = $Raiz.Replace('"', '""')
Set-Content -Path $Caminho -Encoding UTF8 -Value "static class Caminho { public const string Projeto = @""$Escapado""; }"

$Saidas = @(
    @{ Nome = "Iniciar Vagas.exe"; Extra = @() },
    @{ Nome = "Parar Vagas.exe"; Extra = @("/define:PARAR") }
)
foreach ($s in $Saidas) {
    $Destino = Join-Path $Raiz $s.Nome
    & $Csc /nologo /codepage:65001 /target:exe /optimize+ $s.Extra "/out:$Destino" $Fonte $Caminho
    if ($LASTEXITCODE -ne 0) { throw "Falha ao compilar $($s.Nome)" }
    Write-Output "Gerado: $Destino"
}
Remove-Item $Caminho -ErrorAction SilentlyContinue
