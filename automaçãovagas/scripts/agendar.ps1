# Registra a coleta de vagas no Agendador de Tarefas do Windows (usuario atual, sem admin).
#   .\scripts\agendar.ps1                 # a cada 6 horas
#   .\scripts\agendar.ps1 -Horas 3        # a cada 3 horas
#   .\scripts\agendar.ps1 -Remover        # remove o agendamento
param(
    [int]$Horas = 6,
    [switch]$Remover
)

$Nome = "AutomacaoVagas-Coleta"
$Raiz = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Raiz ".venv\Scripts\pythonw.exe"

if ($Remover) {
    Unregister-ScheduledTask -TaskName $Nome -Confirm:$false
    Write-Output "Agendamento '$Nome' removido."
    return
}

if (-not (Test-Path $Python)) {
    throw "Ambiente virtual nao encontrado em $Python. Rode a instalacao do README primeiro."
}

$Acao = New-ScheduledTaskAction -Execute $Python -Argument "-m vagas coletar" -WorkingDirectory $Raiz
$Gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Hours $Horas)
$Opcoes = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries `
    -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $Nome -Action $Acao -Trigger $Gatilho -Settings $Opcoes `
    -Description "Coleta vagas de emprego (automacao de vagas)" -Force | Out-Null

$Info = Get-ScheduledTask -TaskName $Nome | Get-ScheduledTaskInfo
Write-Output "Agendado: '$Nome' a cada $Horas h. Proxima execucao: $($Info.NextRunTime)"
Write-Output "Logs em: $(Join-Path $Raiz 'logs\coleta.log')"
