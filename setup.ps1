$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force .tools | Out-Null
function Get-VerifiedAsset($Uri, $File, $Expected) {
    if (-not (Test-Path -LiteralPath $File)) {
        curl.exe -fLsS --retry 2 $Uri -o "$File.part"
        if ($LASTEXITCODE -ne 0) { throw "Download failed: $Uri" }
        if ((Get-FileHash "$File.part").Hash -ne $Expected) { throw "Checksum mismatch: $Uri" }
        Move-Item -LiteralPath "$File.part" -Destination $File
    }
    if ((Get-FileHash $File).Hash -ne $Expected) { throw "Checksum mismatch: $File" }
}
Get-VerifiedAsset "https://github.com/ggml-org/llama.cpp/releases/download/b13791/llama-b13791-bin-win-vulkan-x64.zip" ".tools/vk.zip" "8b8e6a763365fbc0a1cbe3d782defa2e6dcc46b00cc744d49846df38b7ef238f"
Get-VerifiedAsset "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf" ".tools/model.gguf" "6A1A2EB6D15622BF3C96857206351BA97E1AF16C30D7A74EE38970E434E9407E"
Get-VerifiedAsset "https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q8_0.gguf" ".tools/embed.gguf" "06507C7B42688469C4E7298B0A1E16DEFF06CAF291CF0A5B278C308249C3E439"
Expand-Archive .tools/vk.zip .tools/vk -Force
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv sync --frozen
} else {
    Get-VerifiedAsset "https://github.com/astral-sh/uv/releases/download/0.9.5/uv-x86_64-pc-windows-msvc.zip" ".tools/uv.zip" "515DC53D7553F1357D0ABC1F70ACD921FBB9E30230B1D9A08737236DAA6EE920"
    Expand-Archive .tools/uv.zip .tools -Force
    .tools\uv.exe sync --frozen
}
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
.tools\vk\llama-server.exe --list-devices
