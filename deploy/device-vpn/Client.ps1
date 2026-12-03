param([ValidateSet('install','request','apply','connect','disconnect','check','ssh')][string]$Action='check')
$ErrorActionPreference='Stop'
$bundle=Split-Path $PSScriptRoot -Parent
$settings=Get-Content -LiteralPath (Join-Path $bundle 'server-profile.json') -Raw | ConvertFrom-Json
$local=Join-Path $env:LOCALAPPDATA 'ALOHA\device-vpn'
$wg=Join-Path $env:ProgramFiles 'WireGuard\wg.exe'
$wireguard=Join-Path $env:ProgramFiles 'WireGuard\wireguard.exe'
$keyPath=Join-Path $local 'device.key'
$confPath=Join-Path $local 'alo-vpn.conf'
function Protect-Directory {
 New-Item -ItemType Directory -Path $local -Force | Out-Null
 $account=[Security.Principal.WindowsIdentity]::GetCurrent().Name
 & icacls.exe $local /inheritance:r /grant:r "${account}:(OI)(CI)(F)" 'SYSTEM:(OI)(CI)(F)' | Out-Null
 if($LASTEXITCODE -ne 0){throw 'Cannot protect local VPN credentials'}
}
function Public-Key {
 if(-not (Test-Path -LiteralPath $keyPath)){throw 'Create a device request first'}
 $private=[IO.File]::ReadAllText($keyPath).Trim()
 $public=$private | & $wg pubkey
 if($LASTEXITCODE -ne 0){throw 'Cannot derive device public key'}
 return ($public -join '').Trim()
}
if($Action -eq 'install'){
 Protect-Directory
 $installer=Join-Path $local 'wireguard-installer.exe'
 Invoke-WebRequest -Uri 'https://download.wireguard.com/windows-client/wireguard-installer.exe' -OutFile $installer -UseBasicParsing
 $signature=Get-AuthenticodeSignature -LiteralPath $installer
 if($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'WireGuard'){throw 'Official installer signature verification failed'}
 $process=Start-Process -FilePath $installer -Verb RunAs -PassThru -Wait
 if($process.ExitCode -ne 0){throw 'WireGuard installation failed or was cancelled'}
 exit 0
}
if(-not (Test-Path -LiteralPath $wg)){throw 'Run 01_WireGuard_install.cmd first'}
if($Action -eq 'request'){
 Protect-Directory
 if(-not (Test-Path -LiteralPath $keyPath)){
  $private=& $wg genkey
  if($LASTEXITCODE -ne 0){throw 'Key generation failed'}
  [IO.File]::WriteAllText($keyPath,($private -join '').Trim()+"`n",[Text.Encoding]::ASCII)
 }
 $label=Read-Host 'Device label (example: qwen-laptop)'
 if($label -notmatch '^[a-z][a-z0-9-]{2,39}$'){throw 'Use 3-40 lowercase letters, numbers or hyphens'}
 $request=@{schema_version=1;device_label=$label;public_key=(Public-Key)}
 $dest=Join-Path $bundle '관리자에게_전달';New-Item -ItemType Directory -Path $dest -Force | Out-Null
 $path=Join-Path $dest ($label+'-request.json')
 [IO.File]::WriteAllText($path,($request | ConvertTo-Json),(New-Object Text.UTF8Encoding($false)))
 Write-Host ('Send only this request file to the owner: '+$path)
 Write-Host 'The device private key remains in LocalAppData. Never send device.key or alo-vpn.conf.'
}elseif($Action -eq 'apply'){
 Add-Type -AssemblyName System.Windows.Forms
 $dialog=New-Object System.Windows.Forms.OpenFileDialog;$dialog.Filter='VPN approval (*.json)|*.json'
 if($dialog.ShowDialog() -ne 'OK'){exit 0}
 $approval=Get-Content -LiteralPath $dialog.FileName -Raw | ConvertFrom-Json
 if($approval.schema_version -ne 1 -or $approval.client_public_key -cne (Public-Key)){throw 'Approval does not belong to this device key'}
 foreach($field in @('server_public_key','server_vpn_ip','endpoint','allowed_ips','ssh_known_host','ssh_host_fingerprint','persistent_keepalive')){
  if($approval.$field -cne $settings.$field){throw ('Unexpected server profile: '+$field)}
 }
 if($approval.client_address -notmatch '^10\.77\.42\.(\d{1,3})/32$' -or [int]$Matches[1] -lt 2 -or [int]$Matches[1] -gt 254){throw 'Invalid assigned VPN address'}
 Protect-Directory
 $private=[IO.File]::ReadAllText($keyPath).Trim()
 $config="[Interface]`nPrivateKey = $private`nAddress = $($approval.client_address)`n`n[Peer]`nPublicKey = $($settings.server_public_key)`nEndpoint = $($settings.endpoint)`nAllowedIPs = $($settings.allowed_ips)`nPersistentKeepalive = 25`n"
 [IO.File]::WriteAllText($confPath,$config,[Text.Encoding]::ASCII)
 $registered=Join-Path $local 'approved.json'
 [IO.File]::WriteAllText($registered,($approval | ConvertTo-Json -Depth 4),(New-Object Text.UTF8Encoding($false)))
 Write-Host 'Approval applied. Run 04_VPN_connect.cmd. SSH still requires your registered SSH key.'
}elseif($Action -eq 'ssh'){
 if(-not (Test-Path -LiteralPath (Join-Path $local 'approved.json'))){throw 'Apply your device approval first'}
 Add-Type -AssemblyName System.Windows.Forms
 $dialog=New-Object System.Windows.Forms.FolderBrowserDialog
 $dialog.Description='Select the ALOHA Qwen handoff folder containing connection.json'
 if($dialog.ShowDialog() -ne 'OK'){exit 0}
 $connection=Join-Path $dialog.SelectedPath 'connection.json'
 $known=Join-Path $dialog.SelectedPath 'known_hosts'
 $cfg=Get-Content -LiteralPath $connection -Raw | ConvertFrom-Json
 if($cfg.user -ne 'alo_qwen' -or $cfg.expected_host_fingerprint -cne $settings.ssh_host_fingerprint){throw 'Not the expected Qwen SSH package'}
 $oldHost=& ssh-keygen.exe -F $settings.server_vpn_ip -f $known
 if($LASTEXITCODE -eq 0){
  $temp=Join-Path $local 'verify-host.tmp'
  try{[IO.File]::WriteAllText($temp,($oldHost -join "`n"),[Text.Encoding]::ASCII);$fp=(& ssh-keygen.exe -lf $temp) -join ' ';if($fp -notlike ('*'+$settings.ssh_host_fingerprint+'*')){throw 'Conflicting VPN SSH host key'}}finally{if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp}}
 }else{
  [IO.File]::AppendAllText($known,"`n"+$settings.ssh_known_host+"`n",[Text.Encoding]::ASCII)
 }
 $cfg.server=$settings.server_vpn_ip
 [IO.File]::WriteAllText($connection,($cfg | ConvertTo-Json -Depth 6),(New-Object Text.UTF8Encoding($false)))
 Write-Host 'Qwen SSH package now uses the VPN address. Connect VPN, then run 02_SSH접속.cmd.'
}elseif($Action -eq 'connect' -or $Action -eq 'disconnect'){
 if($Action -eq 'connect' -and -not (Test-Path -LiteralPath $confPath)){throw 'Apply the owner approval first'}
 $argsList=if($Action -eq 'connect'){@('/installtunnelservice',('"'+$confPath+'"'))}else{@('/uninstalltunnelservice','alo-vpn')}
 $process=Start-Process -FilePath $wireguard -ArgumentList $argsList -Verb RunAs -PassThru -Wait
 if($process.ExitCode -ne 0){throw 'VPN operation failed or was cancelled'}
 Write-Host 'VPN operation completed. Check 06_접속점검.cmd next.'
}else{
 Get-Service -Name 'WireGuardTunnel$alo-vpn' -ErrorAction SilentlyContinue | Select-Object Name,Status
 $socket=New-Object Net.Sockets.TcpClient
 try{$task=$socket.ConnectAsync($settings.server_vpn_ip,22);if(-not $task.Wait(5000)){throw 'VPN SSH port connection timed out'};$task.GetAwaiter().GetResult();Write-Host 'VPN server SSH port reachable; SSH account/key authentication remains separate.'}finally{$socket.Dispose()}
}
