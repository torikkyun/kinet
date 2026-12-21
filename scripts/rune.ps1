# Start the CLI bundled with OpenCode Infinite Rune; its folder name changes on every app update.
$cli = Get-ChildItem "$env:APPDATA\rune-opencode\cli\*\opencode-cli.exe" | Sort-Object { $_.Directory.LastWriteTime } -Descending | Select-Object -First 1
if (-not $cli) { throw 'OpenCode Infinite Rune CLI not found; open the Infinite Rune app once.' }
& $cli.FullName --auto @args
