param([ValidateSet('approve','list','disable','profile')][string]$Action='list')
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$settings=Get-Content -LiteralPath (Join-Path $root 'owner-config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg=Get-Content -LiteralPath $settings.connection_file -Raw -Encoding UTF8 | ConvertFrom-Json
$request='{}'
if($Action -eq 'approve'){
 Add-Type -AssemblyName System.Windows.Forms
 $dialog=New-Object System.Windows.Forms.OpenFileDialog
 $dialog.Filter='VPN registration (*.json)|*.json'
 if($dialog.ShowDialog() -ne 'OK'){exit 0}
 $value=Get-Content -LiteralPath $dialog.FileName -Raw -Encoding UTF8 | ConvertFrom-Json
 if($value.schema_version -ne 1 -or $value.device_label -notmatch '^[a-z][a-z0-9-]{2,39}$' -or $value.public_key -notmatch '^[A-Za-z0-9+/]{43}=$'){throw 'Invalid registration request'}
 Write-Host ('Device: '+$value.device_label)
 Write-Host ('Public key: '+$value.public_key)
 Write-Host 'Confirm this device belongs to the intended worker using a separate channel.'
 if((Read-Host 'Type APPROVE to register') -cne 'APPROVE'){exit 0}
 $request=$value | ConvertTo-Json -Compress
}elseif($Action -eq 'disable'){
 $label=Read-Host 'Device label to revoke'
 if($label -notmatch '^[a-z][a-z0-9-]{2,39}$'){throw 'Invalid label'}
 if((Read-Host 'Type REVOKE to disconnect this VPN device') -cne 'REVOKE'){exit 0}
 $request=@{device_label=$label} | ConvertTo-Json -Compress
}
$argsList=@('-i',$cfg.private_key,'-p',[string]$cfg.port,'-o',('UserKnownHostsFile='+$cfg.known_hosts),'-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','-o','IdentitiesOnly=yes',($cfg.user+'@'+$cfg.host),'sudo','python3','/opt/alo-device-vpn/manage_vpn.py',$Action)
$output=$request | & ssh.exe @argsList
if($LASTEXITCODE -ne 0){throw 'VPN management request failed. No success assumed.'}
$result=($output -join "`n") | ConvertFrom-Json
if($Action -eq 'approve'){
 $dest=Join-Path $root '발급결과';New-Item -ItemType Directory -Path $dest -Force | Out-Null
 $path=Join-Path $dest ($result.device_label+'-approval.json')
 [IO.File]::WriteAllText($path,($result | ConvertTo-Json -Depth 5),(New-Object Text.UTF8Encoding($false)))
 Write-Host ('Send this approval file to the worker: '+$path)
}elseif($Action -eq 'list'){
 if(@($result.devices).Count -eq 0){Write-Host '등록된 VPN 기기가 없습니다.'}else{$result.devices | Select-Object device_label,address,active,approved_at,revoked_at | Format-Table -AutoSize}
}else{$result | ConvertTo-Json -Depth 4}
