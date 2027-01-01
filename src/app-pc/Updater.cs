using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace FantaAI
{
    /// <summary>
    /// Aggiornamento dell'app per PC: se nella repo c'è un FantaAI.exe con numero più alto (exe.json), lo scarica
    /// (hash verificato col manifest firmato), sostituisce il file e riparte. Come Updater.java per l'APK.
    /// </summary>
    public static class Updater
    {
        public class Info { public long code; public string exe, note; }

        static string doneHead;
        /// <summary>null se non c'è un exe più nuovo. Senza pubblicazioni nuove dall'ultimo controllo non scarica niente (salvo manual).</summary>
        public static Info Check(bool manual = false)
        {
            try
            {
                string h = Store.Head(); if (!manual && h != null && h == doneHead) return null;
                var j = Json.Parse(Encoding.UTF8.GetString(Store.FetchVerified("exe.json", 65536)));
                doneHead = h;
                long code = Json.L(j, "code"); if (code <= Program.CODE) return null;
                string exe = Regex.Replace(Json.S(j, "exe", "FantaAI.exe"), "[^A-Za-z0-9_.-]", "");
                return new Info { code = code, exe = exe, note = Json.S(j, "note", "Nuova versione di FantaBussola per PC") };
            }
            catch { return null; }
        }

        static bool asking;
        public static void Ask(Info u, Action quit)
        {
            if (asking) return; asking = true;
            try
            {
                if (MessageBox.Show(u.note + "\n\nVuoi aggiornare adesso? Ci vuole un attimo, poi FantaBussola si riapre da sola.", "Aggiornamento FantaBussola",
                    MessageBoxButtons.YesNo, MessageBoxIcon.Information) != DialogResult.Yes) return;
                Install(u); quit();
            }
            catch (Exception e) { MessageBox.Show("Aggiornamento non riuscito: " + e.Message, "FantaBussola"); }
            finally { asking = false; }
        }

        static void Install(Info u)
        {
            byte[] b = Store.FetchVerified(u.exe, 64 * 1024 * 1024);
            string me = Program.SelfExe, dir = Path.GetDirectoryName(me);
            string nu = Path.Combine(dir, Program.NAME + ".new.exe"), old = Path.Combine(dir, Program.NAME + ".old.exe");
            File.WriteAllBytes(nu, b);
            if (File.Exists(old)) File.Delete(old);
            File.Move(me, old);            // Windows permette di rinominare un exe in uso
            File.Move(nu, me);
            Process.Start(new ProcessStartInfo(me, "--updated") { UseShellExecute = false });
        }
    }
}
