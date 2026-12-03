param([ValidatePattern('^[A-Za-z0-9_-]{1,40}$')][string]$DeviceName='alo-pc',[string]$CertificatePath,[switch]$Machine,[ValidatePattern('^https://[^/]+$')][string]$Origin='https://aloha.example.invalid')
$ErrorActionPreference='Stop'
$folder=Join-Path $env:LOCALAPPDATA 'ALOHA\device-auth'
if ($CertificatePath) {
    $CertificatePath=(Resolve-Path -LiteralPath $CertificatePath).Path
    $cert=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new($CertificatePath)
    $folder=Split-Path -Parent $CertificatePath
} else {
    $metadata=Get-Content -LiteralPath (Join-Path $folder ($DeviceName+'.json')) -Raw|ConvertFrom-Json
    $cert=Get-Item -LiteralPath ('Cert:\CurrentUser\My\'+$metadata.thumbprint)
}
if ($cert.Subject -notmatch '^CN=(ALOHA-Device-[a-f0-9]{32})$') {throw 'Unexpected device identity.'}
$cn=$Matches[1]
$value=(@{pattern=$Origin;filter=@{ISSUER=@{CN=$cn};SUBJECT=@{CN=$cn}}}|ConvertTo-Json -Compress -Depth 4)
$results=@()
$hive=if ($Machine) {'HKLM:'} else {'HKCU:'}
foreach ($browser in @(@{name='Edge';path=($hive+'\SOFTWARE\Policies\Microsoft\Edge\AutoSelectCertificateForUrls')},@{name='Chrome';path=($hive+'\SOFTWARE\Policies\Google\Chrome\AutoSelectCertificateForUrls')})) {
    if (-not (Test-Path -LiteralPath $browser.path)) {New-Item -Path $browser.path -Force|Out-Null}
    $existing=Get-Item -LiteralPath $browser.path
    $same=@($existing.GetValueNames()|Where-Object{$existing.GetValue($_) -ceq $value})
    if ($same.Count) {$index=$same[0]} else {
        $index=1
        while ($existing.GetValueNames() -contains [string]$index) {$index++}
        New-ItemProperty -LiteralPath $browser.path -Name ([string]$index) -Value $value -PropertyType String|Out-Null
    }
    $results+=@{browser=$browser.name;policy_index=[string]$index;origin=$Origin;subject=$cn}
}
[IO.File]::WriteAllText((Join-Path $folder ($DeviceName+'-browser-policy.json')),($results|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
$results|ConvertTo-Json
