# Read-only Windows media status for one player. No transport controls or UI.
param([string]$Player = 'cloudmusic.exe', [int]$OwnerId = 0, [switch]$Once)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$propertiesType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Read-MediaResult($operation, $resultType) {
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    if (!$task.Wait(3000)) { throw 'Windows media query timed out' }
    $task.GetAwaiter().GetResult()
}

$manager = Read-MediaResult $managerType::RequestAsync() $managerType
if ($OwnerId) { $owner = Get-Process -Id $OwnerId }
do {
    $session = $manager.GetSessions() | Where-Object {
        $_.SourceAppUserModelId -eq $Player
    } | Select-Object -First 1
    $status = @{state = 'Missing'}
    if ($session) {
        $timeline = $session.GetTimelineProperties()
        $info = Read-MediaResult $session.TryGetMediaPropertiesAsync() $propertiesType
        $status = @{
            state = $session.GetPlaybackInfo().PlaybackStatus.ToString()
            title = $info.Title
            artist = $info.Artist
            duration = $timeline.EndTime.TotalSeconds
            position = $timeline.Position.TotalSeconds
        }
    }
    [Console]::WriteLine(($status | ConvertTo-Json -Compress))
    if (!$Once) { Start-Sleep -Milliseconds 200 }
} until ($Once -or ($OwnerId -and $owner.HasExited))
