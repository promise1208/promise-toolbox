param(
    [switch]$Read,
    [switch]$Follow,
    [ValidateRange(0, 65536)][int]$Bytes = 65536,
    [ValidateRange(1, 65535)][int]$ControlPort = 2324,
    [ValidateRange(1, 65535)][int]$TelnetPort = 2323
)

$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false)

function Read-SharedSerial([hashtable]$Request) {
    $client = [Net.Sockets.TcpClient]::new()
    try {
        $client.ReceiveTimeout = 3000
        $client.SendTimeout = 3000
        $client.Connect([Net.IPAddress]::Loopback, $ControlPort)
        $stream = $client.GetStream()
        $json = $Request | ConvertTo-Json -Compress
        $message = $utf8.GetBytes("SERIAL-SHARE/1 $json" + [char]10)
        $stream.Write($message, 0, $message.Length)
        $reader = [IO.StreamReader]::new($stream, $utf8)
        $response = $reader.ReadLine() | ConvertFrom-Json
        if ($response.service -ne 'serial-share/1') {
            throw 'Unrecognized serial service response.'
        }
        if (!$response.ok) { throw $response.error }
        return $response
    } finally {
        $client.Dispose()
    }
}

try {
    if ($Read -and $Follow) { throw 'Choose -Read or -Follow.' }
    if ($ControlPort -eq 2324 -and $TelnetPort -eq 2323) {
        $launcher = Join-Path $env:USERPROFILE 'bin\serial-share.cmd'
        if (!(Test-Path -LiteralPath $launcher -PathType Leaf)) {
            throw "Shared serial launcher missing: $launcher"
        }
        $null = & $launcher status
        if ($LASTEXITCODE -ne 0) { throw 'Shared serial service could not be started.' }
    }

    if ($Read -or $Follow) {
        $output = [Console]::OpenStandardOutput()
        $redirected = [Console]::IsOutputRedirected
        $decoder = $utf8.GetDecoder()
        $request = @{ op = 'read'; size = $Bytes }
        $generation = $null
        do {
            $response = Read-SharedSerial $request
            $data = [Convert]::FromBase64String($response.data)
            if ($redirected) {
                $output.Write($data, 0, $data.Length)
                $output.Flush()
            } else {
                if ($response.truncated -or $response.generation -ne $generation) { $decoder.Reset() }
                $characters = [char[]]::new($data.Length + 2)
                $count = $decoder.GetChars($data, 0, $data.Length, $characters, 0, !$Follow)
                [Console]::Write($characters, 0, $count)
            }
            $generation = $response.generation
            $request = @{ op = 'read'; size = 65536; cursor = $response.cursor }
            if ($Follow -and $data.Length -eq 0) { Start-Sleep -Milliseconds 120 }
        } while ($Follow)
        return
    }

    if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        throw 'Interactive mode requires a console. Use -Read or -Follow for redirection.'
    }

    Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public static class SharedSerialTerminal
{
    private const byte Iac = 255;
    private const byte Will = 251;
    private const byte Wont = 252;
    private const byte Do = 253;
    private const byte Dont = 254;
    private const byte Sub = 250;
    private const byte EndSub = 240;

    [DllImport("kernel32.dll")]
    private static extern IntPtr GetStdHandle(int handle);

    [DllImport("kernel32.dll")]
    private static extern bool GetConsoleMode(IntPtr handle, out uint mode);

    [DllImport("kernel32.dll")]
    private static extern bool SetConsoleMode(IntPtr handle, uint mode);

    private enum TelnetState { Data, Command, Option, Sub, SubCommand }

    private sealed class TelnetDecoder
    {
        private TelnetState state;
        private byte command;
        public bool Negotiated { get; private set; }

        public int Decode(NetworkStream stream, byte[] input, int length, byte[] output)
        {
            int written = 0;
            for (int index = 0; index < length; index++)
            {
                byte value = input[index];
                switch (state)
                {
                    case TelnetState.Data:
                        if (value == Iac) state = TelnetState.Command;
                        else output[written++] = value;
                        break;
                    case TelnetState.Command:
                        state = TelnetState.Data;
                        if (value == Iac) output[written++] = Iac;
                        else if (value >= Will && value <= Dont)
                        {
                            command = value;
                            state = TelnetState.Option;
                        }
                        else if (value == Sub) state = TelnetState.Sub;
                        break;
                    case TelnetState.Option:
                        state = TelnetState.Data;
                        if (command == Will || command == Do)
                        {
                            bool accepted = value == 0 || (command == Will && (value == 1 || value == 3));
                            byte answer = command == Will ? (accepted ? Do : Dont) : (accepted ? Will : Wont);
                            stream.Write(new byte[] { Iac, answer, value }, 0, 3);
                            if (accepted) Negotiated = true;
                        }
                        break;
                    case TelnetState.Sub:
                        if (value == Iac) state = TelnetState.SubCommand;
                        break;
                    case TelnetState.SubCommand:
                        state = value == EndSub ? TelnetState.Data : TelnetState.Sub;
                        break;
                }
            }
            return written;
        }
    }

    public static void Run(int port)
    {
        bool previousControlC = Console.TreatControlCAsInput;
        IntPtr output = GetStdHandle(-11);
        uint previousMode;
        bool restoreMode = GetConsoleMode(output, out previousMode)
            && SetConsoleMode(output, previousMode | 0x0004);
        try
        {
            Console.TreatControlCAsInput = true;
            Console.Error.WriteLine("F12: exit viewer. Ctrl+C: send to device.");
            using (var client = new TcpClient())
            {
                client.NoDelay = true;
                client.SendTimeout = 1000;
                client.Connect(IPAddress.Loopback, port);
                var stream = client.GetStream();
                var telnet = new TelnetDecoder();
                var utf8 = new UTF8Encoding(false);
                var decoder = utf8.GetDecoder();
                var encoder = utf8.GetEncoder();
                var received = new byte[8192];
                var payload = new byte[received.Length];
                var characters = new char[received.Length + 2];
                var send = new byte[8];
                var keyCharacter = new char[1];
                var handshake = Stopwatch.StartNew();
                while (true)
                {
                    if (client.Client.Poll(0, SelectMode.SelectRead))
                    {
                        int length = stream.Read(received, 0, received.Length);
                        int count = telnet.Decode(stream, received, length, payload);
                        int chars = decoder.GetChars(payload, 0, count, characters, 0, length == 0);
                        Console.Write(characters, 0, chars);
                        if (length == 0) return;
                    }

                    if (!telnet.Negotiated && handshake.ElapsedMilliseconds >= 3000)
                        throw new IOException("Telnet handshake timed out.");

                    if (telnet.Negotiated && Console.KeyAvailable)
                    {
                        ConsoleKeyInfo key = Console.ReadKey(true);
                        if (key.Key == ConsoleKey.F12) return;
                        char value = key.Key == ConsoleKey.Enter ? '\r' : key.KeyChar;
                        if (value != '\0')
                        {
                            keyCharacter[0] = value;
                            int size = encoder.GetBytes(keyCharacter, 0, 1, send, 0, false);
                            stream.Write(send, 0, size);
                        }
                    }
                    else Thread.Sleep(10);
                }
            }
        }
        finally
        {
            Console.TreatControlCAsInput = previousControlC;
            if (restoreMode) SetConsoleMode(output, previousMode);
        }
    }
}
"@
    [SharedSerialTerminal]::Run($TelnetPort)
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 1
}

