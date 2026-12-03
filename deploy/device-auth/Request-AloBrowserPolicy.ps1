param([ValidatePattern('^[A-Za-z0-9_-]{1,40}$')][string]$DeviceName='alo-pc',[ValidatePattern('^https://[^/]+$')][string]$Origin='https://aloha.example.invalid')
$ErrorActionPreference='Stop'
$certificate=Join-Path $env:LOCALAPPDATA ('ALOHA\device-auth\'+$DeviceName+'.cer')
if (-not (Test-Path -LiteralPath $certificate)) {throw 'Create the device certificate under your normal Windows account first.'}
$scriptPath=Join-Path $PSScriptRoot 'Enable-AloDeviceBrowser.ps1'
$arguments=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$scriptPath+'"'),'-DeviceName',$DeviceName,'-CertificatePath',('"'+$certificate+'"'),'-Machine','-Origin',$Origin)
# Windows UAC confirmation must be performed by the person running this helper.
$windowsPowerShell=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$process=Start-Process -FilePath $windowsPowerShell -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -Wait -PassThru
if ($process.ExitCode -ne 0) {throw 'Browser policy installation failed or was cancelled.'}
Write-Host 'ALOHA certificate auto-selection configured for this site. Restart Edge or Chrome.'
