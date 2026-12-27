# Windows PowerShell 5.1. A line is a single ASCII base64-encoded PNG.
# Replies are ASCII, with recognized text transported as base64-encoded UTF-8.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
    $null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
    $null = [Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
    $null = [Windows.Storage.Streams.DataWriter,Windows.Storage.Streams,ContentType=WindowsRuntime]
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
            $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters().Count -eq 1 -and
            $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1' } |
        Select-Object -First 1
    $storeTask = $asTask.MakeGenericMethod([uint32])
    $decodeTask = $asTask.MakeGenericMethod([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmapTask = $asTask.MakeGenericMethod([Windows.Graphics.Imaging.SoftwareBitmap])
    $ocrTask = $asTask.MakeGenericMethod([Windows.Media.Ocr.OcrResult])
    function Receive-WinRTResult($operation, $converter) {
        $task = $converter.Invoke($null, @($operation))
        return $task.GetAwaiter().GetResult()
    }
    $engines = @()
    $languages = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    foreach ($tag in @('zh-Hans-CN','en-US')) {
        $lang = $languages | Where-Object { $_.LanguageTag -eq $tag } | Select-Object -First 1
        if ($null -ne $lang) {
            $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
            if ($null -ne $engine) { $engines += $engine }
        }
    }
    if ($engines.Count -eq 0) { throw 'Unavailable' }
    [Console]::WriteLine('READY')
} catch {
    [Console]::WriteLine('INIT_ERROR ' + $_.InvocationInfo.ScriptLineNumber)
    exit 1
}

while ($null -ne ($line = [Console]::ReadLine())) {
    $stream = $null
    $writer = $null
    $bitmap = $null
    try {
        $bytes = [Convert]::FromBase64String($line)
        $stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
        $writer = [Windows.Storage.Streams.DataWriter]::new($stream)
        $writer.WriteBytes($bytes)
        $null = Receive-WinRTResult ($writer.StoreAsync()) $storeTask
        $null = $writer.DetachStream()
        $stream.Seek(0)
        $decoder = Receive-WinRTResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) $decodeTask
        $bitmap = Receive-WinRTResult ($decoder.GetSoftwareBitmapAsync()) $bitmapTask
        $text = ''
        foreach ($engine in $engines) {
            $result = Receive-WinRTResult ($engine.RecognizeAsync($bitmap)) $ocrTask
            $text = [string]$result.Text
            if (-not [string]::IsNullOrWhiteSpace($text)) { break }
        }
        [Console]::WriteLine('OK ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
    } catch {
        [Console]::WriteLine('ERROR ' + $_.InvocationInfo.ScriptLineNumber)
    } finally {
        if ($null -ne $bitmap) { $bitmap.Dispose() }
        if ($null -ne $writer) { $writer.Dispose() }
        if ($null -ne $stream) { $stream.Dispose() }
    }
}
