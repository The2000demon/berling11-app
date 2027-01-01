using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace FantaAI
{
    /// <summary>Finestra con la pagina di FantaAI (stessa pagina dell'APK) e il ponte B11Native.</summary>
    public class Web : Form
    {
        public static string LoaderDir;
        const string HOST = "app.fantaai", HOME = "https://" + HOST + "/index.html";
        /// <summary>Come nell'APK: la pagina non scarica nulla da sola, passa dal ponte. In più le anteprime YouTube.</summary>
        const string CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
            + "font-src https://fonts.gstatic.com data:; img-src data: https://i.ytimg.com; connect-src 'none'; frame-src https://www.youtube-nocookie.com https://www.youtube.com; object-src 'none'; base-uri 'none'; form-action 'none'";
        static readonly Regex LIVE = new Regex(@"^live/g[0-9]{1,3}\.json$");
        const string SHIM = @"(function(){if(location.host!=='app.fantaai'||!window.chrome||!chrome.webview)return;
var w=chrome.webview,s=function(o){w.postMessage(JSON.stringify(o))};
window.B11Native={get:function(u,c){s({k:'get',u:String(u),c:String(c)})},setCtx:function(j){s({k:'ctx',j:String(j)})},embed:function(){return true}};
window.B11Desktop=true;})();";

        readonly WebView2 wv = new WebView2();
        bool ready;

        public Web()
        {
            Text = "FantaBussola"; Icon = App.AppIcon; BackColor = ColorTranslator.FromHtml("#0b1a12");
            StartPosition = FormStartPosition.CenterScreen; MinimumSize = new Size(380, 560);
            var wa = Screen.PrimaryScreen.WorkingArea;
            Size = new Size(Math.Min(1100, wa.Width - 80), Math.Min(900, wa.Height - 60));
            wv.Dock = DockStyle.Fill; wv.DefaultBackgroundColor = BackColor; Controls.Add(wv);
            Load += async (s, e) => await Init();
        }

        async Task Init()
        {
            try
            {
                if (LoaderDir != null) CoreWebView2Environment.SetLoaderDllFolderPath(LoaderDir);
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Store.Dir, "WebView2"));
                await wv.EnsureCoreWebView2Async(env);
            }
            catch (Exception ex)
            {
                if (MessageBox.Show("Per funzionare FantaBussola usa Microsoft Edge WebView2, che su questo PC manca o non parte.\n\n"
                    + "Vuoi aprire la pagina di Microsoft per installarlo (gratis, 2 minuti)? Poi riapri FantaBussola.\n\n(" + ex.Message + ")",
                    "FantaBussola", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) == DialogResult.Yes)
                    Open("https://go.microsoft.com/fwlink/p/?LinkId=2124703");
                return;
            }
            var cw = wv.CoreWebView2; var st = cw.Settings;
            st.AreDevToolsEnabled = false; st.AreHostObjectsAllowed = false; st.IsStatusBarEnabled = false;
            st.IsGeneralAutofillEnabled = false; st.IsPasswordAutosaveEnabled = false; st.AreBrowserAcceleratorKeysEnabled = true;
            await cw.AddScriptToExecuteOnDocumentCreatedAsync(SHIM);
            cw.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            cw.WebResourceRequested += OnRequest;
            cw.NavigationStarting += (s, e) =>
            {
                if (e.Uri.StartsWith("https://" + HOST + "/")) return;
                e.Cancel = true; if (e.IsUserInitiated) Open(e.Uri);
            };
            cw.NewWindowRequested += (s, e) => { e.Handled = true; Open(e.Uri); };
            // Nei riquadri solo il player YouTube degli highlights.
            cw.FrameNavigationStarting += (s, e) =>
            {
                Uri f; if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out f)) { e.Cancel = true; return; }
                if (f.Scheme == "about") return;
                if (!(f.Scheme == "https" && (f.Host == "www.youtube-nocookie.com" || f.Host == "www.youtube.com"))) e.Cancel = true;
            };
            // Video a schermo intero.
            FormBorderStyle prevBorder = FormBorderStyle; FormWindowState prevState = WindowState;
            cw.ContainsFullScreenElementChanged += (s, e) =>
            {
                if (cw.ContainsFullScreenElement) { prevBorder = FormBorderStyle; prevState = WindowState; FormBorderStyle = FormBorderStyle.None; if (WindowState == FormWindowState.Maximized) WindowState = FormWindowState.Normal; WindowState = FormWindowState.Maximized; }
                else { FormBorderStyle = prevBorder; WindowState = prevState; }
            };
            cw.WebMessageReceived += OnMessage;
            ready = true; cw.Navigate(HOME);
        }

        static readonly string[] VIDEO = { ".youtube-nocookie.com", ".youtube.com", ".ytimg.com", ".googlevideo.com", ".ggpht.com", ".gstatic.com", ".google.com", ".doubleclick.net" };
        static bool VideoHost(string h)
        {
            if (h == "jnn-pa.googleapis.com") return true;
            foreach (var d in VIDEO) if (h == d.Substring(1) || h.EndsWith(d)) return true;
            return false;
        }

        static void Open(string uri) { if (uri != null && uri.StartsWith("https://")) try { Process.Start(new ProcessStartInfo(uri) { UseShellExecute = true }); } catch { } }

        void OnRequest(object s, CoreWebView2WebResourceRequestedEventArgs e)
        {
            var u = new Uri(e.Request.Uri); var env = wv.CoreWebView2.Environment;
            if (u.Scheme == "https" && u.Host == HOST)
            {
                if (u.AbsolutePath == "/index.html")
                    e.Response = env.CreateWebResourceResponse(new MemoryStream(Store.Page()), 200, "OK",
                        "Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nContent-Security-Policy: " + CSP);
                else e.Response = env.CreateWebResourceResponse(null, 404, "Not Found", "");
                return;
            }
            if (u.Scheme == "https" && (u.Host == "fonts.googleapis.com" || u.Host == "fonts.gstatic.com" || u.Host == "i.ytimg.com")) return;
            if (u.Scheme == "https" && VideoHost(u.Host)) return; // player YouTube degli highlights (solo dentro il riquadro, la pagina principale non può andarci)
            e.Response = env.CreateWebResourceResponse(null, 403, "Forbidden", "");
        }

        void OnMessage(object s, CoreWebView2WebMessageReceivedEventArgs e)
        {
            if (!e.Source.StartsWith("https://" + HOST + "/")) return;
            object m; try { m = Json.Parse(e.TryGetWebMessageAsString()); } catch { return; }
            string k = Json.S(m, "k"), cb = Json.S(m, "c");
            if (k == "ctx")
            {
                string j = Json.S(m, "j"); if (j.Length > 20000) return;
                if (j != "") try { Json.Parse(j); } catch { return; }
                Store.SetCtx(j); return;
            }
            if (!Regex.IsMatch(cb, "^c[0-9]{1,9}$")) return;
            if (k == "get")
            {
                string url = Json.S(m, "u");
                Task.Run(() =>
                {
                    try
                    {
                        if (url.StartsWith(Store.ESPN) || url.StartsWith(Store.NEWS)) { Done(cb, true, Store.Http(url)); return; }
                        if (url.StartsWith(Store.BASE))
                        {
                            string p = url.Substring(Store.BASE.Length); int q = p.IndexOf('?'); if (q >= 0) p = p.Substring(0, q);
                            if (LIVE.IsMatch(p)) { Done(cb, true, Encoding.UTF8.GetString(Store.FetchVerified(p, 1 << 20))); return; }
                        }
                        Done(cb, false, "indirizzo non consentito");
                    }
                    catch (Exception ex) { Done(cb, false, ex.Message); }
                });
            }
        }

        void Done(string cb, bool ok, string txt)
        {
            string js = "window.__b11cb&&window.__b11cb(" + Json.Quote(cb) + "," + (ok ? "true" : "false") + "," + Json.Quote(txt) + ")";
            try { BeginInvoke((Action)(() => { if (ready && wv.CoreWebView2 != null && wv.CoreWebView2.Source.StartsWith(HOME)) wv.CoreWebView2.ExecuteScriptAsync(js); })); } catch { }
        }

        /// <summary>Ricarica la pagina (dopo che sono arrivati dati nuovi).</summary>
        public void Reload() { if (ready) try { wv.CoreWebView2.Navigate(HOME); } catch { } }

        /// <summary>Pagina nuova scaricata: finestra nascosta = ricarica; aperta = tasto "Nuova versione" della pagina (se la pagina è vecchia e non lo ha, ricarica).</summary>
        public async void Nuova()
        {
            if (!ready || wv.CoreWebView2 == null) return;
            if (!Visible || WindowState == FormWindowState.Minimized) { Reload(); return; }
            try { string r = await wv.CoreWebView2.ExecuteScriptAsync("typeof window.__b11nuova=='function'?(window.__b11nuova(),1):0"); if (r != "1") Reload(); } catch { Reload(); }
        }
    }
}
