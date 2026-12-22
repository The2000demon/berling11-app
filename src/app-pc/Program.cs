using System.Collections.Generic;
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace FantaAI
{
    static class Program
    {
        /// <summary>Numero di versione dell'app per PC: alzarlo a ogni nuovo FantaAI.exe (vedi exe.json nella repo).</summary>
        public const int CODE = 8;
        public const string VERSION = "1.7";
        public const string NAME = "FantaAI";      // nome tecnico: cartelle, registro, processo, file di aggiornamento (NON cambiarlo)
        public const string TITLE = "FantaBussola"; // nome che vede l'utente
        public static readonly string InstallDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", NAME);
        public static string InstalledExe { get { return Path.Combine(InstallDir, NAME + ".exe"); } }
        public static string SelfExe { get { return Assembly.GetExecutingAssembly().Location; } }
        const string UNINST = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FantaAI";
        const string RUN = @"Software\Microsoft\Windows\CurrentVersion\Run";
        public static EventWaitHandle ShowEvent;

        [STAThread]
        static void Main(string[] args)
        {
            AppDomain.CurrentDomain.AssemblyResolve += ResolveEmbedded;
            Run(args);
        }

        [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
        // Separato da Main così le DLL di WebView2 (incluse nell'exe) si caricano dopo aver agganciato AssemblyResolve.
        static void Run(string[] args)
        {
            Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
            bool background = Array.IndexOf(args, "--background") >= 0;
            Store.Bundled = Res;

            if (Array.IndexOf(args, "--uninstall") >= 0) { Uninstall(); return; }

            bool created;
            bool restart = Array.IndexOf(args, "--updated") >= 0 || Array.IndexOf(args, "--first") >= 0;
            for (int i = 0; ; i++)
            {
                ShowEvent = new EventWaitHandle(false, EventResetMode.AutoReset, "FantaAI.Mostra.b11", out created);
                if (created) break;
                if (!restart || i > 30) { ShowEvent.Set(); return; } // già aperta: la porto in primo piano
                ShowEvent.Dispose(); Thread.Sleep(500);              // la versione vecchia si sta chiudendo
            }

            if (!SamePath(SelfExe, InstalledExe))
            {
                // Primo avvio dal file scaricato: copio FantaAI nella cartella programmi dell'utente e creo i collegamenti.
                try { Install(); }
                catch (Exception e) { MessageBox.Show("Non sono riuscito a installare " + TITLE + ":\n" + e.Message + "\n\nApro comunque l'app da qui.", TITLE); goto avvia; }
                ShowEvent.Dispose(); ShowEvent = null;
                Process.Start(new ProcessStartInfo(InstalledExe, "--first") { UseShellExecute = false });
                return;
            }
            try { var old = Path.Combine(InstallDir, NAME + ".old.exe"); if (File.Exists(old)) File.Delete(old); } catch { }
            // Dopo un aggiornamento (o la prima volta con questa versione) rinfresco collegamenti e icone di Windows.
            if (Store.Read("icona_v.txt") != CODE.ToString()) { RefreshIcons(); try { Store.Write("icona_v.txt", System.Text.Encoding.ASCII.GetBytes(CODE.ToString())); } catch { } }

        avvia:
            CopyLoader();
            Application.Run(new App(background, Array.IndexOf(args, "--first") >= 0, Array.IndexOf(args, "--updated") >= 0));
        }

        static bool SamePath(string a, string b) { return string.Equals(Path.GetFullPath(a).TrimEnd('\\'), Path.GetFullPath(b).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase); }

        // ---------- risorse incluse nell'exe ----------
        public static byte[] Res(string name)
        {
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("res." + name))
            {
                if (s == null) return null; var ms = new MemoryStream(); s.CopyTo(ms); return ms.ToArray();
            }
        }

        static Assembly ResolveEmbedded(object sender, ResolveEventArgs a)
        {
            string n = new AssemblyName(a.Name).Name + ".dll";
            var b = Res(n); return b == null ? null : Assembly.Load(b);
        }

        /// <summary>WebView2Loader.dll è nativa: la scrivo nella cartella dati e dico a WebView2 dove trovarla.</summary>
        static void CopyLoader()
        {
            var b = Res("WebView2Loader.dll"); if (b == null) return;
            string dir = Path.Combine(Store.Dir, "bin", CODE.ToString()); string f = Path.Combine(dir, "WebView2Loader.dll");
            try { Directory.CreateDirectory(dir); if (!File.Exists(f) || new FileInfo(f).Length != b.Length) File.WriteAllBytes(f, b); } catch { }
            Web.LoaderDir = dir;
        }

        // ---------- installazione per l'utente (niente diritti di amministratore) ----------
        static void Install()
        {
            Directory.CreateDirectory(InstallDir);
            for (int i = 0; ; i++)
            {
                try { File.Copy(SelfExe, InstalledExe, true); break; }
                catch (IOException) { if (i > 20) throw; Thread.Sleep(500); } // una versione vecchia si sta chiudendo
            }
            string desk = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string start = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
            Shortcut(Path.Combine(desk, TITLE + ".lnk"));
            Shortcut(Path.Combine(start, TITLE + ".lnk"));
            using (var k = Registry.CurrentUser.CreateSubKey(UNINST))
            {
                k.SetValue("DisplayName", TITLE); k.SetValue("DisplayVersion", VERSION); k.SetValue("Publisher", TITLE);
                k.SetValue("DisplayIcon", InstalledExe); k.SetValue("InstallLocation", InstallDir);
                k.SetValue("UninstallString", "\"" + InstalledExe + "\" --uninstall");
                k.SetValue("NoModify", 1); k.SetValue("NoRepair", 1);
            }
        }

        [System.Runtime.InteropServices.DllImport("shell32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
        static extern void SHChangeNotify(int eventId, uint flags, string item1, IntPtr item2);

        /// <summary>Windows tiene in memoria la vecchia icona: rifaccio i collegamenti esistenti e avviso Esplora risorse.</summary>
        static void RefreshIcons()
        {
            try
            {
                var dirs = new[] { Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Environment.GetFolderPath(Environment.SpecialFolder.Programs) };
                var links = new List<string>();
                foreach (var d in dirs)
                {
                    // collegamento col vecchio nome (FantaAI.lnk): lo sostituisco con quello col nome nuovo
                    string vecchio = Path.Combine(d, NAME + ".lnk"), nuovo = Path.Combine(d, TITLE + ".lnk");
                    bool c = File.Exists(nuovo) || File.Exists(vecchio);
                    if (File.Exists(vecchio)) try { File.Delete(vecchio); } catch { }
                    if (c) { if (File.Exists(nuovo)) try { File.Delete(nuovo); } catch { } Shortcut(nuovo); links.Add(nuovo); }
                }
                try { using (var k = Registry.CurrentUser.OpenSubKey(UNINST, true)) if (k != null) { k.SetValue("DisplayName", TITLE); k.SetValue("Publisher", TITLE); k.SetValue("DisplayVersion", VERSION); } } catch { }
                const uint PATHW = 0x0005, FLUSH = 0x1000;
                SHChangeNotify(0x00002000, PATHW | FLUSH, InstalledExe, IntPtr.Zero); // SHCNE_UPDATEITEM
                foreach (var l in links) if (File.Exists(l)) SHChangeNotify(0x00002000, PATHW | FLUSH, l, IntPtr.Zero);
                SHChangeNotify(0x08000000, FLUSH, null, IntPtr.Zero);                  // SHCNE_ASSOCCHANGED: ricarica le icone
                try { Process.Start(new ProcessStartInfo("ie4uinit.exe", "-show") { CreateNoWindow = true, UseShellExecute = false }); } catch { }
            }
            catch { }
        }

        static void Shortcut(string lnk)
        {
            try
            {
                var t = Type.GetTypeFromProgID("WScript.Shell"); object sh = Activator.CreateInstance(t);
                object sc = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, sh, new object[] { lnk });
                var st = sc.GetType();
                st.InvokeMember("TargetPath", BindingFlags.SetProperty, null, sc, new object[] { InstalledExe });
                st.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, sc, new object[] { InstallDir });
                st.InvokeMember("IconLocation", BindingFlags.SetProperty, null, sc, new object[] { InstalledExe + ",0" });
                st.InvokeMember("Description", BindingFlags.SetProperty, null, sc, new object[] { TITLE + " - fantacalcio" });
                st.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
            }
            catch { }
        }

        public static bool Autostart
        {
            get { using (var k = Registry.CurrentUser.OpenSubKey(RUN)) return k != null && k.GetValue(NAME) != null; }
        }
        public static void SetAutostart(bool on)
        {
            using (var k = Registry.CurrentUser.CreateSubKey(RUN))
            { if (on) k.SetValue(NAME, "\"" + InstalledExe + "\" --background"); else k.DeleteValue(NAME, false); }
        }

        static void Uninstall()
        {
            if (MessageBox.Show("Vuoi disinstallare " + TITLE + " da questo PC?", TITLE, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
            foreach (var p in Process.GetProcessesByName(NAME)) { if (p.Id != Process.GetCurrentProcess().Id) try { p.Kill(); p.WaitForExit(3000); } catch { } }
            try { SetAutostart(false); } catch { }
            try { Registry.CurrentUser.DeleteSubKeyTree(UNINST, false); } catch { }
            foreach (var d in new[] { Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Environment.GetFolderPath(Environment.SpecialFolder.Programs) })
                foreach (var f in new[] { Path.Combine(d, NAME + ".lnk"), Path.Combine(d, TITLE + ".lnk") })
                try { File.Delete(f); } catch { }
            // Cancello app e dati dopo che questo processo si è chiuso.
            string cmd = "/c timeout /t 3 /nobreak >nul & rmdir /s /q \"" + InstallDir + "\" & rmdir /s /q \"" + Store.Dir + "\"";
            Process.Start(new ProcessStartInfo("cmd.exe", cmd) { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
            MessageBox.Show(TITLE + " è stata disinstallata.", TITLE);
        }
    }
}
