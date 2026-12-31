# Builds the program.
#
#   pwsh -File tools\build.ps1             one file:  dist\VRChat-Translator-<version>.exe
#   pwsh -File tools\build.ps1 -Folder     a folder:  dist\VRChat-Translator\ and a zip of it
#                                          (starts a few seconds faster than the one-file program)
#   -DistPath dist\next                    build beside a copy of the program that is running
#   -Python <path to python.exe>           another environment than .venv-app
#
# The program carries the CPU local runtimes (faster-whisper, sherpa-onnx, CTranslate2, llama.cpp).
# Model weights, NVIDIA CUDA libraries and the optional CUDA llama/sherpa backends are downloaded
# separately in Settings on first use. PyAV, NVIDIA's Python packages and PyTorch stay out.

param([switch]$Folder, [string]$DistPath = "dist", [string]$Python = "", [string]$MixerBuild = "", [string]$WhisperBuild = "")

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = if ($Python) { $Python } else { Join-Path $root ".venv-app\Scripts\python.exe" }
$version = (& $py -c "import ui; print(ui.__version__)").Trim()
$name = "VRChat-Translator"
$shape = if ($Folder) { "--onedir" } else { "--onefile" }
$mixerArgs = @()
$whisperDir = if ($WhisperBuild) { $WhisperBuild } else { Join-Path $root 'assets/whisper-vulkan' }
$whisperDll = Join-Path $whisperDir 'art_whisper_vulkan.dll'
if (!(Test-Path -LiteralPath $whisperDll)) { throw 'Build the Vulkan runtime first with tools/build-whisper-vulkan.ps1, or pass -WhisperBuild.' }
$whisperLicense = Join-Path $whisperDir 'whisper.cpp-LICENSE.txt'
if (!(Test-Path -LiteralPath $whisperLicense)) { throw 'Missing whisper.cpp license in the runtime folder.' }
$mixerArgs += @('--add-binary', "$whisperDll;assets/whisper-vulkan", '--add-data', "$whisperLicense;assets/whisper-vulkan")
if ($MixerBuild) {
    foreach ($dll in @('VrctMicApo.dll', 'VrctApoProducer.dll')) {
        $nativeFile = Join-Path $MixerBuild $dll
        if (!(Test-Path -LiteralPath $nativeFile)) { throw "Missing microphone mixer: $dll" }
        $mixerArgs += @('--add-binary', "$nativeFile;assets/apo")
    }
}

# The compact base program bundles the CPU llama.cpp DLLs (8 MB wheel) and no CUDA-only
# backends. CUDA llama.cpp and the sherpa-onnx CUDA provider are downloaded on demand with
# the first GPU model (engine/local_model.py).
$buildCache = Join-Path $root ".tools\build-cache"
New-Item -ItemType Directory -Force $buildCache | Out-Null
$llamaCpuWheel = Join-Path $buildCache "llama_cpp_python-0.3.36-py3-none-win_amd64.whl"
if (!(Test-Path -LiteralPath $llamaCpuWheel)) {
    & $py -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" `
        "https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.36/llama_cpp_python-0.3.36-py3-none-win_amd64.whl" `
        $llamaCpuWheel
    if ($LASTEXITCODE -ne 0) { throw "Could not download the CPU llama-cpp-python wheel" }
}
$llamaCpuHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $llamaCpuWheel).Hash.ToLower()
if ($llamaCpuHash -ne "ae5e88a2cf464e5a2dde7c8898c2d5c71cc24d03cac6396bf7509456bde0b9fb") {
    Remove-Item -LiteralPath $llamaCpuWheel -Force
    throw "The CPU llama-cpp-python wheel failed its SHA-256 check"
}
$site = (& $py -c "import importlib.util, pathlib; s = importlib.util.find_spec('llama_cpp'); print(pathlib.Path(list(s.submodule_search_locations)[0]).parent)").Trim()
$llamaLib = Join-Path $site "llama_cpp\lib"
$llamaBackup = Join-Path $buildCache "llama_cpp_lib_cuda"
if (Test-Path -LiteralPath $llamaBackup) { Remove-Item -Recurse -Force -LiteralPath $llamaBackup }
$llamaHadLib = Test-Path -LiteralPath $llamaLib
if ($llamaHadLib) { Move-Item -LiteralPath $llamaLib -Destination $llamaBackup -Force }
$hiddenCuda = @()
$buildExit = 0
try {
    & $py -c "import pathlib, sys, zipfile; z=zipfile.ZipFile(sys.argv[1]); out=pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True); [out.joinpath(n.rsplit('/',1)[-1]).write_bytes(z.read(n)) for n in z.namelist() if n.startswith('llama_cpp/lib/') and n.endswith('.dll')]" `
        $llamaCpuWheel $llamaLib
    if ($LASTEXITCODE -ne 0) { throw "Could not stage the CPU llama-cpp-python DLLs" }
    $hiddenDir = Join-Path $buildCache "hidden"
    New-Item -ItemType Directory -Force $hiddenDir | Out-Null
    foreach ($file in @((Join-Path $site "bin\ggml-cuda.dll"), (Join-Path $site "sherpa_onnx\lib\onnxruntime_providers_cuda.dll"), (Join-Path $site "sherpa_onnx\lib\onnxruntime_providers_tensorrt.dll"))) {
        if (Test-Path -LiteralPath $file) {
            $hide = Join-Path $hiddenDir ([IO.Path]::GetFileName($file))
            Move-Item -LiteralPath $file -Destination $hide -Force
            $hiddenCuda += ,@($file, $hide)
        }
    }
    & $py -m PyInstaller app.py --noconfirm --clean --windowed $shape --name $name @mixerArgs `
        --distpath $DistPath --workpath build --specpath build `
        --icon "$root\assets\icon.ico" `
        --add-data "$root\engine\assets;engine\assets" --add-data "$root\assets\icon.ico;assets" --add-data "$root\assets\icon.png;assets" `
        --add-data "$root\assets\vr;assets\vr" --add-data "$root\assets\hand;assets\hand" `
        --collect-data zhconv --collect-data certifi `
        --collect-binaries sounddevice --collect-data _sounddevice_data `
        --collect-all pyaudiowpatch `
        --collect-binaries soxr --collect-binaries onnxruntime `
        --collect-binaries openvr `
        --hidden-import proctap._native --hidden-import engine.speech --hidden-import engine.translators `
        --collect-all sherpa_onnx --collect-all tokenizers --collect-all ctranslate2 --collect-binaries llama_cpp `
        --hidden-import engine.local_inference --hidden-import engine.local_model --hidden-import ui.local_download --hidden-import ui.switch_dialog `
        --hidden-import http.client --hidden-import queue `
        --exclude-module av --exclude-module hf_xet `
        --exclude-module scipy --exclude-module nvidia --exclude-module torch `
        --exclude-module pytest --exclude-module tkinter `
        --exclude-module openvr.glframework --exclude-module openvr.gl_renderer `
        --exclude-module openvr.color_cube_actor --exclude-module openvr.tracked_devices_actor `
        --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets `
        --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml --exclude-module PySide6.Qt3DCore `
        --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf --exclude-module PySide6.QtCharts
    $buildExit = $LASTEXITCODE
} finally {
    foreach ($pair in $hiddenCuda) {
        if (Test-Path -LiteralPath $pair[1]) { Move-Item -LiteralPath $pair[1] -Destination $pair[0] -Force }
    }
    if (Test-Path -LiteralPath $llamaLib) { Remove-Item -Recurse -Force -LiteralPath $llamaLib }
    if ($llamaHadLib -and (Test-Path -LiteralPath $llamaBackup)) {
        Move-Item -LiteralPath $llamaBackup -Destination $llamaLib -Force
    }
}
if ($buildExit -ne 0) { throw "PyInstaller failed" }

New-Item -ItemType Directory -Force (Join-Path $root "dist") | Out-Null
if ($Folder) {
    $out = Join-Path $root "dist\$name-$version-win64.zip"
    if (Test-Path $out) { Remove-Item $out }
    Compress-Archive -Path (Join-Path $root "$DistPath\$name") -DestinationPath $out -CompressionLevel Optimal
} else {
    $out = Join-Path $root "dist\$name-$version.exe"
    Copy-Item (Join-Path $root "$DistPath\$name.exe") $out -Force
}
"{0}  {1:N0} MB" -f $out, ((Get-Item $out).Length / 1MB)
