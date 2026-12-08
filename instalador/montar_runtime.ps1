# Monta a pasta "runtime": um Python próprio do Corte. com todas as bibliotecas.
# Assim quem instala não precisa ter Python. Roda no GitHub (ao lançar versão) ou no seu PC.
#   powershell -ExecutionPolicy Bypass -File instalador\montar_runtime.ps1
$ErrorActionPreference = 'Stop'
$PyVer = '3.12.8'
$Root = Split-Path -Parent $PSScriptRoot
$Rt = Join-Path $Root 'runtime'
if (Test-Path $Rt) { Remove-Item -Recurse -Force $Rt }
New-Item -ItemType Directory $Rt | Out-Null

$zip = Join-Path $env:TEMP "python-$PyVer-embed.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip
Expand-Archive $zip -DestinationPath $Rt -Force

# libera o "import site" para o pip e as bibliotecas funcionarem
$pth = Get-ChildItem $Rt -Filter 'python*._pth' | Select-Object -First 1
(Get-Content $pth.FullName) -replace '^#\s*import site', 'import site' | Set-Content $pth.FullName
Add-Content $pth.FullName 'Lib\site-packages'

$getpip = Join-Path $env:TEMP 'get-pip.py'
Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip
& "$Rt\python.exe" $getpip --no-warn-script-location
# O Python "embeddable" ignora o ambiente isolado que o pip cria para compilar pacotes
# (ex.: proxy_tools, do pywebview). Por isso instalamos setuptools/wheel antes
# e compilamos sem isolamento.
& "$Rt\python.exe" -m pip install --no-warn-script-location setuptools wheel
if ($LASTEXITCODE -ne 0) { throw 'pip (setuptools) falhou' }
& "$Rt\python.exe" -m pip install --no-warn-script-location --no-build-isolation -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip falhou' }

# carimbo: o Corte. só reinstala bibliotecas se o requirements.txt mudar numa atualização
$h = (Get-FileHash (Join-Path $Root 'requirements.txt') -Algorithm SHA1).Hash.ToLower()
Set-Content (Join-Path $Rt '.requisitos') $h -NoNewline
Write-Host "runtime pronto em $Rt"
