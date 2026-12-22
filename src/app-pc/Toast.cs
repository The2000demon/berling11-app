using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32;
using Windows.Data.Xml.Dom;
using Windows.UI.Notifications;

namespace FantaAI
{
    /// <summary>
    /// Notifiche vere di Windows 10/11 (centro notifiche). Ogni notifica ha un'etichetta: se arrivano dettagli
    /// (tipo di gol, assist) si aggiorna la STESSA notifica invece di mandarne un'altra.
    /// </summary>
    public static class Toast
    {
        const string AUMID = "FantaAI.ZioRicky";
        static ToastNotifier notifier;
        public static Action OnClick = () => { };

        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        static extern int SetCurrentProcessExplicitAppUserModelID(string id);

        public static bool Init()
        {
            try
            {
                string png = Store.P("icona.png");
                var b = Program.Res("icon256.png");
                if (b != null) { Directory.CreateDirectory(Store.Dir); File.WriteAllBytes(png, b); }
                using (var k = Registry.CurrentUser.CreateSubKey(@"Software\Classes\AppUserModelId\" + AUMID))
                { k.SetValue("DisplayName", "FantaBussola"); if (b != null) k.SetValue("IconUri", png); k.SetValue("IconBackgroundColor", "FF2F7D31"); }
                SetCurrentProcessExplicitAppUserModelID(AUMID);
                notifier = ToastNotificationManager.CreateToastNotifier(AUMID);
                return true;
            }
            catch { notifier = null; return false; }
        }

        static string X(string s) { return System.Security.SecurityElement.Escape(s ?? ""); }

        /// <summary>false = non riuscita (il chiamante usa il fumetto classico).</summary>
        public static bool Show(string title, string body, string tag, bool update)
        {
            if (notifier == null) return false;
            try
            {
                var data = new NotificationData(); data.Values["t"] = title; data.Values["b"] = body;
                if (update)
                {
                    // Aggiorna la notifica già mandata; se l'utente l'ha già chiusa non ne mando un'altra.
                    data.SequenceNumber = 2;
                    notifier.Update(data, tag, "live");
                    return true;
                }
                data.SequenceNumber = 1;
                var xml = new XmlDocument();
                xml.LoadXml("<toast><visual><binding template=\"ToastGeneric\"><text>{t}</text><text>{b}</text></binding></visual></toast>");
                var n = new ToastNotification(xml) { Tag = tag, Group = "live", Data = data };
                n.Activated += (s, e) => OnClick();
                notifier.Show(n);
                return true;
            }
            catch { return false; }
        }
    }
}
