param([ValidatePattern('^[A-Za-z0-9_-]{1,40}$')][string]$DeviceName='alo-pc')
$ErrorActionPreference='Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }
$folder=Join-Path $env:LOCALAPPDATA 'ALOHA\device-auth'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$metadataPath=Join-Path $folder ($DeviceName+'.json')
$created=$false
$key=$null
$certificate=$null
try {
    if (Test-Path -LiteralPath $metadataPath) {
        $prior=Get-Content -LiteralPath $metadataPath -Raw | ConvertFrom-Json
        $certificate=Get-Item -LiteralPath ('Cert:\CurrentUser\My\'+$prior.thumbprint) -ErrorAction Stop
        if ($certificate.NotAfter -lt (Get-Date).AddDays(1)) { throw 'The device certificate must be renewed and registered again.' }
        $deviceId=$prior.device_id
    } else {
        $deviceId=[guid]::NewGuid().ToString('N')
        $parameters=[System.Security.Cryptography.CngKeyCreationParameters]::new()
        $parameters.Provider=[System.Security.Cryptography.CngProvider]::new('Microsoft Platform Crypto Provider')
        $parameters.ExportPolicy=[System.Security.Cryptography.CngExportPolicies]::None
        $parameters.KeyUsage=[System.Security.Cryptography.CngKeyUsages]::Signing
        $parameters.Parameters.Add([System.Security.Cryptography.CngProperty]::new('Length',[BitConverter]::GetBytes(2048),[System.Security.Cryptography.CngPropertyOptions]::None))
        $key=[System.Security.Cryptography.CngKey]::Create([System.Security.Cryptography.CngAlgorithm]::Rsa,('ALOHA-Device-'+$deviceId),$parameters)
        $created=$true
        $rsa=[System.Security.Cryptography.RSACng]::new($key)
        $subject=[System.Security.Cryptography.X509Certificates.X500DistinguishedName]::new('CN=ALOHA-Device-'+$deviceId)
        $request=[System.Security.Cryptography.X509Certificates.CertificateRequest]::new($subject,$rsa,[System.Security.Cryptography.HashAlgorithmName]::SHA256,[System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
        $request.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($false,$false,0,$true))
        $request.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new([System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::DigitalSignature,$true))
        $eku=[System.Security.Cryptography.OidCollection]::new()
        [void]$eku.Add([System.Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.2'))
        $request.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($eku,$false))
        $certificate=$request.CreateSelfSigned([DateTimeOffset]::Now.AddMinutes(-5),[DateTimeOffset]::Now.AddDays(45))
        $certificate.FriendlyName='ALOHA device - '+$DeviceName
        $store=[System.Security.Cryptography.X509Certificates.X509Store]::new('My','CurrentUser')
        $store.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadWrite)
        try {$store.Add($certificate)} finally {$store.Close()}
    }
    $private=[System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($certificate)
    if ($private -isnot [System.Security.Cryptography.RSACng] -or $private.Key.Provider.Provider -ne 'Microsoft Platform Crypto Provider' -or $private.Key.ExportPolicy -ne [System.Security.Cryptography.CngExportPolicies]::None) {
        throw 'A nonexportable TPM key is required; no software fallback is allowed.'
    }
    $challenge=[Text.Encoding]::UTF8.GetBytes('ALOHA-local-device-check-'+[guid]::NewGuid().ToString('N'))
    $signature=$private.SignData($challenge,[System.Security.Cryptography.HashAlgorithmName]::SHA256,[System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
    $public=[System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($certificate)
    if (-not $public.VerifyData($challenge,$signature,[System.Security.Cryptography.HashAlgorithmName]::SHA256,[System.Security.Cryptography.RSASignaturePadding]::Pkcs1)) {throw 'TPM signature verification failed.'}
    $der=$certificate.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert)
    $certificatePath=Join-Path $folder ($DeviceName+'.cer')
    [IO.File]::WriteAllBytes($certificatePath,$der)
    $sha=[System.Security.Cryptography.SHA256]::Create()
    try {$sha256=([BitConverter]::ToString($sha.ComputeHash($der))).Replace('-','').ToLowerInvariant()} finally {$sha.Dispose()}
    $result=[ordered]@{device_name=$DeviceName;device_id=$deviceId;thumbprint=$certificate.Thumbprint;serial=$certificate.SerialNumber;sha256=$sha256;public_certificate=$certificatePath;subject=$certificate.Subject;provider=$private.Key.Provider.Provider;exportable=$false;signature_verified=$true;expires=$certificate.NotAfter.ToUniversalTime().ToString('o')}
    [IO.File]::WriteAllText($metadataPath,($result|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
    $result|ConvertTo-Json
} catch {
    if ($created -and $key) {
        if ($certificate) {Remove-Item -LiteralPath ('Cert:\CurrentUser\My\'+$certificate.Thumbprint) -ErrorAction SilentlyContinue}
        $key.Delete()
    }
    throw
}
