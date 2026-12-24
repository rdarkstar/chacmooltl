# Arma el paquete MSIX para la Microsoft Store a partir de la carpeta portable
# que dejó build_portable.sh (se corre en GitHub Actions, en Windows).
#
#   build_msix.ps1 -Source dist\ChacMoolTL-3.0.3-windows -Version 3.0.3
#
# Deja en dist\:
#   ChacMoolTL-<versión>-tienda.msix   sin firmar: es el que se sube a Partner
#                                    Center (la Tienda lo firma)
#   ChacMoolTL-<versión>-prueba.msix   firmado con un certificado de prueba,
#   ChacMoolTL-prueba.cer              para instalarlo a mano antes de enviarlo

param(
    [Parameter(Mandatory = $true)] [string] $Source,
    [Parameter(Mandatory = $true)] [string] $Version
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Source = (Resolve-Path $Source).Path
$dist = Split-Path -Parent $Source

# herramientas del SDK de Windows (vienen en los servidores de GitHub)
$sdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\makeappx.exe" |
    Sort-Object FullName | Select-Object -Last 1
if (-not $sdk) { throw 'No se encontró makeappx.exe (SDK de Windows)' }
$makeappx = $sdk.FullName
$signtool = Join-Path $sdk.DirectoryName 'signtool.exe'
Write-Host "== SDK: $($sdk.DirectoryName)"

# la Tienda pide versión X.Y.Z.0 (solo números; el último siempre 0)
$nums = @(($Version -replace '[^0-9.].*$', '').Split('.') | Where-Object { $_ -ne '' })
while ($nums.Count -lt 3) { $nums += '0' }
$msixVersion = ($nums[0..2] -join '.') + '.0'
Write-Host "== versión del paquete: $msixVersion"

# carpeta del paquete: el programa + logotipos + manifiesto
$root = Join-Path $dist 'msix-root'
if (Test-Path $root) { Remove-Item -Recurse -Force $root }
Copy-Item -Recurse $Source $root
Copy-Item -Recurse (Join-Path $here 'msix\Assets') (Join-Path $root 'Assets')
(Get-Content -Raw (Join-Path $here 'msix\AppxManifest.xml')).Replace('@VERSION@', $msixVersion) |
    Set-Content -Encoding UTF8 (Join-Path $root 'AppxManifest.xml')

$store = Join-Path $dist "ChacMoolTL-$Version-tienda.msix"
$test = Join-Path $dist "ChacMoolTL-$Version-prueba.msix"
& $makeappx pack /o /h SHA256 /d $root /p $store
if ($LASTEXITCODE -ne 0) { throw "makeappx falló ($LASTEXITCODE)" }
Copy-Item $store $test

# copia de prueba: certificado propio con el mismo Publisher del manifiesto
[xml]$manifest = Get-Content (Join-Path $root 'AppxManifest.xml')
$publisher = $manifest.Package.Identity.Publisher
$cert = New-SelfSignedCertificate -Type Custom -Subject $publisher `
    -KeyUsage DigitalSignature -FriendlyName 'Chac Mool TL (prueba)' `
    -CertStoreLocation 'Cert:\CurrentUser\My' `
    -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}')
$password = ConvertTo-SecureString -String ([guid]::NewGuid().ToString()) -Force -AsPlainText
$pfx = Join-Path $env:RUNNER_TEMP 'prueba.pfx'
Export-PfxCertificate -Cert $cert -FilePath $pfx -Password $password | Out-Null
Export-Certificate -Cert $cert -FilePath (Join-Path $dist 'ChacMoolTL-prueba.cer') | Out-Null
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($password))
& $signtool sign /fd SHA256 /f $pfx /p $plain $test
if ($LASTEXITCODE -ne 0) { throw "signtool falló ($LASTEXITCODE)" }
Remove-Item $pfx
Copy-Item (Join-Path $here 'msix\PRUEBA.txt') (Join-Path $dist 'PRUEBA.txt')

Remove-Item -Recurse -Force $root
Get-ChildItem $dist -Filter 'ChacMoolTL-*' | Format-Table Name, Length
