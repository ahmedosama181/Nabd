// Nabd.exe - gives Nabd a proper Windows starter with its own icon. It only runs Start-Windows.bat next to it.
// Build (the compiler is part of Windows, nothing to install), from this folder:
//   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe /platform:anycpu /win32icon:..\..\assets\nabd.ico /r:System.Windows.Forms.dll /out:..\..\Nabd.exe Nabd.cs
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Nabd")]
[assembly: AssemblyProduct("Nabd")]
[assembly: AssemblyDescription("Nabd - Egyptian pound market pulse")]
[assembly: AssemblyCopyright("(c) 2026 Ahmed Osama, MIT License")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Program
{
    [STAThread]
    static void Main()
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string starter = Path.Combine(folder, "Start-Windows.bat");
        if (!File.Exists(starter) || !File.Exists(Path.Combine(folder, "app.py")))
        {
            MessageBox.Show("Nabd's files are not next to this program.\n\nIf you opened it from inside the ZIP, unzip the whole folder first, then open Nabd again.",
                "Nabd", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        try
        {
            Process.Start(new ProcessStartInfo(starter) { WorkingDirectory = folder, UseShellExecute = true });
        }
        catch (Exception ex)
        {
            MessageBox.Show("Nabd could not start.\n\n" + ex.Message, "Nabd", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
