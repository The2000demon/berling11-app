using System;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace FantaAI
{
    /// <summary>L'app vive vicino all'orologio: la finestra si apre e si chiude, le notifiche live restano attive.</summary>
    public class App : ApplicationContext
    {
        public static Icon AppIcon = LoadIcon();
        readonly NotifyIcon tray = new NotifyIcon();
        readonly CancellationTokenSource cts = new CancellationTokenSource();
        readonly SynchronizationContext ui;
        readonly Control invoker = new Control();
        Web win; bool quitting, toasts; DateTime lastCheck = DateTime.MinValue; long askedCode; readonly object checkLk = new object();
        ToolStripMenuItem miNotif, miAuto;

        static Icon LoadIcon() { var b = Program.Res("app.ico"); return b == null ? SystemIcons.Application : new Icon(new MemoryStream(b)); }
        static bool NotifOn { get { return Store.Read("notifiche.txt") != "no"; } }

        public App(bool background, bool first, bool updated)
        {
            invoker.CreateControl(); ui = SynchronizationContext.Current;
            tray.Icon = AppIcon; tray.Text = "FantaBussola"; tray.Visible = true;
            var menu = new ContextMenuStrip();
            menu.Items.Add("Apri FantaBussola", null, (s, e) => ShowWin()).Font = new Font(menu.Font, FontStyle.Bold);
            miNotif = new ToolStripMenuItem("Notifiche live delle partite", null, (s, e) => { Store.Write("notifiche.txt", Encoding.ASCII.GetBytes(NotifOn ? "no" : "si")); miNotif.Checked = NotifOn; }) { Checked = NotifOn };
            miAuto = new ToolStripMenuItem("Avvia con Windows", null, (s, e) => { try { Program.SetAutostart(!Program.Autostart); } catch { } miAuto.Checked = Program.Autostart; }) { Checked = Program.Autostart };
            menu.Items.Add(miNotif); menu.Items.Add(miAuto);
            menu.Items.Add("Cerca aggiornamenti", null, (s, e) => Task.Run(() => CheckAll(true)));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Esci", null, (s, e) => Quit());
            tray.ContextMenuStrip = menu;
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) ShowWin(); };
            tray.BalloonTipClicked += (s, e) => ShowWin();

            // Un'altra copia di FantaAI chiede di mostrare la finestra.
            new Thread(() => { while (!cts.IsCancellationRequested) { if (Program.ShowEvent.WaitOne(1000)) Ui(ShowWin); } }) { IsBackground = true }.Start();

            try { toasts = Toast.Init(); Toast.OnClick = () => Ui(ShowWin); } catch { toasts = false; }
            var live = new Live
            {
                Wanted = () => NotifOn,
                Notify = (t, b, mine, tag, upd) => Ui(() =>
                {
                    if (toasts && Toast.Show(t, b, tag, upd)) return;
                    if (!upd) tray.ShowBalloonTip(15000, t, b, mine ? ToolTipIcon.Warning : ToolTipIcon.Info); // il fumetto non si aggiorna
                }),
                Status = s => Ui(() => tray.Text = Trim63(s == "" ? "FantaBussola" : "FantaBussola · " + s)),
            };
            new Thread(() => live.Run(cts.Token)) { IsBackground = true, Name = "live" }.Start();
            // Ogni 30": è uscito qualcosa? (1,5 KB se no). Pagina nuova = tasto "Nuova versione" o ricarica, exe nuovo = domanda.
            new Thread(() => { Thread.Sleep(30000); while (!cts.IsCancellationRequested) { try { CheckAll(false); } catch { } cts.Token.WaitHandle.WaitOne(30000); } }) { IsBackground = true, Name = "aggiornamenti" }.Start();

            if (!background) ShowWin();
            if (first) tray.ShowBalloonTip(8000, "FantaBussola è installata", "La trovi sul Desktop e nel menu Start. Quando chiudi la finestra resta qui vicino all'orologio per le notifiche live.", ToolTipIcon.Info);
            if (updated) tray.ShowBalloonTip(5000, "FantaBussola aggiornata", "Versione " + Program.VERSION, ToolTipIcon.Info);
            Task.Run(() => { Thread.Sleep(4000); CheckAll(false); });
        }

        static string Trim63(string s) { return s.Length > 63 ? s.Substring(0, 62) + "…" : s; }
        void Ui(Action a) { try { invoker.BeginInvoke(a); } catch { } }

        void ShowWin()
        {
            if (win == null || win.IsDisposed)
            {
                win = new Web();
                win.FormClosing += (s, e) =>
                {
                    if (quitting || e.CloseReason != CloseReason.UserClosing) return;
                    e.Cancel = true; win.Hide();
                    if (Store.Read("avviso_chiusura.txt") == null)
                    {
                        Store.Write("avviso_chiusura.txt", new byte[] { 49 });
                        tray.ShowBalloonTip(8000, "FantaBussola resta attiva", "È qui vicino all'orologio per le notifiche live. Per chiuderla del tutto: tasto destro sull'icona → Esci.", ToolTipIcon.Info);
                    }
                };
                win.Activated += (s, e) => { if ((DateTime.Now - lastCheck).TotalSeconds > 10) Task.Run(() => CheckAll(false)); };
            }
            win.Show(); if (win.WindowState == FormWindowState.Minimized) win.WindowState = FormWindowState.Normal;
            win.Activate(); win.BringToFront();
            if (Store.Read("avvio_chiesto.txt") == null) invoker.BeginInvoke((Action)AskAutostart);
        }

        /// <summary>Una sola volta: chiede se avviare FantaAI con il PC (non è attivo di default).</summary>
        void AskAutostart()
        {
            if (Store.Read("avvio_chiesto.txt") != null) return;
            Store.Write("avvio_chiesto.txt", new byte[] { 49 });
            bool si = MessageBox.Show(win, "Vuoi che FantaBussola si avvii da sola quando accendi il PC?\n\nCosì ricevi le notifiche live delle partite anche senza aprirla. "
                + "Puoi cambiare idea quando vuoi: tasto destro sull'icona di FantaBussola vicino all'orologio → Avvia con Windows.",
                "FantaBussola", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
            try { Program.SetAutostart(si); } catch { }
            miAuto.Checked = Program.Autostart;
        }

        /// <summary>Dati e pagina nuovi + nuova versione dell'app per PC.</summary>
        void CheckAll(bool manual)
        {
            lock (checkLk)
            {
            lastCheck = DateTime.Now;
            bool data = Store.Update();
            if (data) Ui(() => { if (win != null) win.Nuova(); });
            var u = Updater.Check(manual);
            if (u != null && (manual || u.code != askedCode)) { askedCode = u.code; Ui(() => Updater.Ask(u, Quit)); } // "No" = non richiedo per la stessa versione fino al prossimo avvio
            else if (manual) Ui(() => tray.ShowBalloonTip(4000, "FantaBussola", data ? "Dati aggiornati." : "Hai già l'ultima versione.", ToolTipIcon.Info));
            }
        }

        public void Quit()
        {
            quitting = true; cts.Cancel(); tray.Visible = false; tray.Dispose();
            if (win != null && !win.IsDisposed) win.Close();
            ExitThread();
        }
    }
}
