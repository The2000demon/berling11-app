using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading;

namespace FantaAI
{
    /// <summary>
    /// Durante le partite legge ESPN ogni minuto e manda le notifiche (come LiveService dell'APK).
    /// Gira finché FantaAI è aperta, anche ridotta a icona vicino all'orologio.
    /// </summary>
    public class Live
    {
        public const long PRE = 5 * 60000L, WIN = 150 * 60000L;
        public Action<string, string, bool, string, bool> Notify = (t, b, mine, tag, upd) => { };   // titolo, testo, è tuo/avversario, etichetta, aggiorna una notifica già mandata
        public Action<string> Status = s => { };
        public Func<bool> Wanted = () => true;                               // notifiche attive?
        readonly HashSet<string> seen, init, done;
        readonly Dictionary<string, string> sig = new Dictionary<string, string>();
        readonly Dictionary<string, long> sumAt = new Dictionary<string, long>();
        readonly Dictionary<string, long> pend = new Dictionary<string, long>();
        static readonly TimeZoneInfo Rome = FindRome();

        static TimeZoneInfo FindRome()
        {
            foreach (var id in new[] { "W. Europe Standard Time", "Europe/Rome" }) try { return TimeZoneInfo.FindSystemTimeZoneById(id); } catch { }
            return TimeZoneInfo.Local;
        }

        public Live()
        {
            seen = Load("seen"); init = Load("init"); done = Load("done");
            if (seen.Count > 3000) seen.Clear();
        }
        static HashSet<string> Load(string k) { var s = Store.Read("live_" + k + ".txt"); return new HashSet<string>(s == null ? new string[0] : s.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries)); }
        void Save() { foreach (var kv in new[] { ("seen", seen), ("init", init), ("done", done) }) try { Store.Write("live_" + kv.Item1 + ".txt", Encoding.UTF8.GetBytes(string.Join("\n", kv.Item2))); } catch { } }

        /// <summary>Etichetta corta e stabile della notifica (serve per aggiornarla).</summary>
        public static string Tag(string key) { using (var h = System.Security.Cryptography.SHA256.Create()) return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(key)), 0, 8).Replace("-", ""); }

        public static long Now() { return DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(); }
        static DateTime RomeTime(long ms) { return TimeZoneInfo.ConvertTimeFromUtc(DateTimeOffset.FromUnixTimeMilliseconds(ms).UtcDateTime, Rome); }

        /// <summary>Un giro di controllo. Restituisce true se c'è una partita in corso o imminente.</summary>
        public bool Tick()
        {
            LiveCore core; try { core = LiveCore.FromJson(Store.AppData(), Store.Ctx()); } catch { return false; }
            long now = Now();
            var act = core.matches.Where(m => now >= m.ko - PRE && now <= m.ko + WIN && !done.Contains(m.id)).ToList();
            if (act.Count == 0) { Status(""); return false; }
            var status = new List<string>();
            try
            {
                var sbs = new Dictionary<string, object>();
                foreach (var m in act) { string d = RomeTime(m.ko).ToString("yyyyMMdd"); if (!sbs.ContainsKey(d)) sbs[d] = Json.Parse(Store.Http(Store.ESPN + "scoreboard?dates=" + d)); }
                foreach (var m in act)
                {
                    var e = LiveCore.EventFor(sbs[RomeTime(m.ko).ToString("yyyyMMdd")], m); if (e == null) continue;
                    string st = LiveCore.State(e), sc = LiveCore.Score(e, m);
                    if (st == "pre") { status.Add(m.casa.ToUpperInvariant() + "-" + m.trasf.ToUpperInvariant() + " alle " + RomeTime(m.ko).ToString("HH:mm")); continue; }
                    status.Add(sc + (st == "post" ? " (finale)" : " " + LiveCore.Clock(e)));
                    var notes = new List<LiveCore.Note>(core.FromScoreboard(e, m));
                    string s = st + "|" + sc + "|" + notes.Count; long last;
                    string prev; sig.TryGetValue(m.id, out prev);
                    object sum = null;
                    if (s != prev || !sumAt.TryGetValue(m.id, out last) || now - last > 5 * 60000L || st == "post" || LiveCore.HasPending(pend, m))
                    {
                        sig[m.id] = s; sumAt[m.id] = now;
                        try { sum = Json.Parse(Store.Http(Store.ESPN + "summary?event=" + Json.S(e, "id"))); notes.AddRange(core.FromSummary(sum, m, sc)); } catch { }
                    }
                    notes = core.Ready(notes, sum, m, now, pend, seen);
                    bool first = !init.Contains(m.id) && now > m.ko + 10 * 60000L; // app aperta a partita iniziata: niente raffica
                    foreach (var n in notes)
                    {
                        bool upd = n.update;
                        if (!upd && seen.Contains(n.key)) continue;
                        seen.Add(n.key); if (n.rich || first) seen.Add(n.DetailKey);
                        if (first || !Wanted()) continue;
                        bool mine = n.text.Contains("(tuo)") || (core.opp != "" && n.text.Contains("(" + core.opp + ")"));
                        int k = n.text.IndexOf(':');
                        string title = k > 0 ? n.text.Substring(0, k) : "FantaBussola";
                        Notify(mine ? "FantaBussola · " + title : title, k > 0 ? n.text.Substring(k + 1).Trim() : n.text, mine, Tag(n.key), upd);
                    }
                    init.Add(m.id);
                    if (st == "post")
                    {
                        done.Add(m.id);
                        if (core.Relevant(m) && !seen.Contains(m.id + "|fine")) { seen.Add(m.id + "|fine"); if (Wanted()) Notify("Finale", sc, true, Tag(m.id + "|fine"), false); }
                    }
                }
                Save();
                Status(status.Count == 0 ? "In attesa del calcio d'inizio" : string.Join(" · ", status));
            }
            catch { Status("Connessione assente, riprovo tra un minuto"); }
            return true;
        }

        /// <summary>Ciclo continuo: ogni minuto durante le partite, altrimenti ogni 2 minuti; ogni 2 minuti controlla pagina e dati nuovi e ricarica da sola.</summary>
        public void Run(CancellationToken ct, Action onData)
        {
            long lastUpd = 0;
            while (!ct.IsCancellationRequested)
            {
                long now = Now();
                if (now - lastUpd > 2 * 60000L - 5000) { lastUpd = now; if (Store.Update()) onData(); }
                bool live = false; try { live = Tick(); } catch { }
                ct.WaitHandle.WaitOne(live ? 60000 : 2 * 60000);
            }
        }
    }
}
