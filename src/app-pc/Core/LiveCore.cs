using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace FantaAI
{
    /// <summary>Logica pura del live (porting di LiveCore.java): confronta i dati ESPN e produce i testi delle notifiche.</summary>
    public class LiveCore
    {
        public class Player { public string n, club, tag, s, i, team = ""; }
        public class Match { public string id, casa, trasf; public long ko; }
        public class Note { public string key, text; public bool big; public Note(string k, string t, bool b) { key = k; text = t; big = b; } }

        public readonly List<Player> players = new List<Player>();
        public readonly List<Match> matches = new List<Match>();
        public string mia = "", opp = "";
        static readonly HashSet<string> BIG = new HashSet<string> { "golFatto", "rigoreSegnato", "rigoreSbagliato", "rigoreAssegnato", "autogol", "espulso", "infortunio" };
        static readonly Dictionary<string, string> LBL = new Dictionary<string, string> {
            {"golFatto","GOL"},{"rigoreSegnato","RIGORE SEGNATO"},{"rigoreSbagliato","RIGORE SBAGLIATO"},{"rigoreAssegnato","RIGORE PROCURATO"},
            {"autogol","AUTOGOL"},{"espulso","ESPULSO"},{"infortunio","INFORTUNIO"},{"ammonito","AMMONITO"},{"assist","ASSIST"} };

        public static LiveCore FromJson(object a, string ctx)
        {
            var c = new LiveCore(); c.mia = Json.S(a, "mia"); c.opp = Json.S(a, "opp");
            var p = Json.A(a, "partite");
            if (p != null) foreach (var o in p) c.matches.Add(new Match { id = Json.S(o, "id"), casa = Json.S(o, "casa"), trasf = Json.S(o, "trasf"), ko = Json.L(o, "ko") });
            var g = Json.A(a, "players");
            if (g != null) foreach (List<object> o in g.OfType<List<object>>()) c.players.Add(Mk(Json.At(o, 0), Json.At(o, 1), Json.At(o, 2), Json.At(o, 3)));
            object x = null; if (!string.IsNullOrEmpty(ctx)) try { x = Json.Parse(ctx); } catch { }
            var cp = x == null ? null : Json.A(x, "p");
            if (cp != null && cp.Count > 0 && cp.Count <= 80)
            {
                var seen = new HashSet<string>();
                foreach (var o in cp.OfType<List<object>>()) { if (o.Count < 3) continue; string t = Json.At(o, 2); if (t != "mine" && t != "opp") continue; seen.Add(Json.At(o, 0) + "|" + Json.At(o, 1)); }
                c.players.RemoveAll(q => seen.Contains(q.n + "|" + q.club));
                foreach (var q in c.players) if (q.tag == "mine" || q.tag == "opp") q.tag = q.team == "" ? "lega" : q.team;
                foreach (var o in cp.OfType<List<object>>())
                {
                    if (o.Count < 3) continue; string t = Json.At(o, 2); if (t != "mine" && t != "opp") continue;
                    c.players.Add(Mk(Json.At(o, 0), Json.At(o, 1), t, t == "mine" ? Json.S(x, "team") : Json.S(x, "opp")));
                }
                c.mia = Json.S(x, "team", c.mia); c.opp = Json.S(x, "opp", "");
            }
            return c;
        }

        static readonly Regex INIZ = new Regex(@"^(.*?)\s+([A-Z][a-z]{0,2})\.$");
        static Player Mk(string n, string club, string tag, string team)
        {
            var x = new Player { n = n, club = club, tag = tag, team = team ?? "" };
            var mm = INIZ.Match(n);
            if (mm.Success) { x.s = Nrm(mm.Groups[1].Value); x.i = Nrm(mm.Groups[2].Value); } else { x.s = Nrm(n); x.i = ""; }
            return x;
        }

        public static string Nrm(string s)
        {
            if (s == null) return "";
            var d = s.Normalize(NormalizationForm.FormD); var b = new StringBuilder();
            foreach (char ch in d) if (CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark && CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.SpacingCombiningMark && CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.EnclosingMark) b.Append(ch);
            string t = b.ToString().ToLowerInvariant();
            t = Regex.Replace(t, "[^a-z ]", " "); return Regex.Replace(t, @"\s+", " ").Trim();
        }

        public Player Find(string disp, string club)
        {
            if (disp == null) return null; string d = " " + Nrm(disp) + " ";
            foreach (var x in players)
            {
                if (club != null && x.club != club) continue;
                if (x.s != "" && d.Contains(" " + x.s + " ") && (x.i == "" || d.Trim().StartsWith(x.i))) return x;
            }
            return null;
        }

        public static string ClubOf(string teamText, Match m) { string s = Nrm(teamText); if (s.Contains(m.casa)) return m.casa; if (s.Contains(m.trasf)) return m.trasf; return null; }

        public bool Relevant(Match m) { return players.Any(x => (x.tag == "mine" || x.tag == "opp") && (x.club == m.casa || x.club == m.trasf)); }

        static List<object> Competitors(object e) { return Json.A(((List<object>)Json.A(e, "competitions"))[0], "competitors"); }
        static string TeamText(object t) { return Json.S(t, "displayName") + " " + Json.S(t, "shortDisplayName") + " " + Json.S(t, "name"); }

        public static object EventFor(object sb, Match m)
        {
            var ev = Json.A(sb, "events"); if (ev == null) return null;
            foreach (var e in ev)
            {
                bool a = false, b = false;
                foreach (var c in Competitors(e)) { string cl = ClubOf(TeamText(Json.O(c, "team")), m); if (m.casa == cl) a = true; if (m.trasf == cl) b = true; }
                if (a && b) return e;
            }
            return null;
        }

        public static string Score(object e, Match m)
        {
            string h = "0", a = "0";
            foreach (var c in Competitors(e)) { if (Json.S(c, "homeAway") == "home") h = Json.S(c, "score", "0"); else a = Json.S(c, "score", "0"); }
            return (m.casa + " " + h + "-" + a + " " + m.trasf).ToUpperInvariant();
        }
        public static string State(object e) { return Json.S(Json.O(Json.O(e, "status"), "type"), "state"); }
        public static string Clock(object e) { return Json.S(Json.O(e, "status"), "displayClock"); }

        Note MkNote(Match m, string tipo, string min, string disp, string club, string sc)
        {
            Player p = disp == null ? null : (club != null ? Find(disp, club) : (Find(disp, m.casa) ?? Find(disp, m.trasf)));
            if (club == null && p != null) club = p.club;
            string who = p == null ? "" : p.tag == "mine" ? " (tuo)" : p.tag == "opp" ? " (" + opp + ")" : " (" + p.tag + ")";
            bool mine = p != null && (p.tag == "mine" || p.tag == "opp");
            if (!mine && !BIG.Contains(tipo)) return null;
            string chi = p != null ? p.n : (disp ?? "?");
            string t = min + "' " + LBL[tipo] + ": " + chi + (club != null ? " (" + club.ToUpperInvariant() + ")" : "") + who + " · " + sc;
            return new Note(m.id + "|" + tipo + "|" + min + "|" + Nrm(disp), t, BIG.Contains(tipo));
        }

        static string Min(object x, string k) { var c = Json.O(x, k); return c != null ? Json.S(c, "displayValue").Replace("'", "") : ""; }

        public List<Note> FromScoreboard(object e, Match m)
        {
            var outl = new List<Note>(); string sc = Score(e, m);
            var comp = ((List<object>)Json.A(e, "competitions"))[0];
            var tid = new Dictionary<string, string>();
            foreach (var c in Json.A(comp, "competitors")) { var t = Json.O(c, "team"); tid[Json.S(t, "id")] = ClubOf(TeamText(t), m); }
            var d = Json.A(comp, "details");
            if (d != null) foreach (var x in d)
                {
                    string tx = Json.S(Json.O(x, "type"), "text").ToLowerInvariant(); string min = Min(x, "clock");
                    var ath = Json.A(x, "athletesInvolved"); string disp = ath != null && ath.Count > 0 ? Json.S(ath[0], "displayName", null) : null;
                    string club = null; var tm = Json.O(x, "team"); if (tm != null) tid.TryGetValue(Json.S(tm, "id"), out club);
                    string tipo = null;
                    if (Json.B(x, "ownGoal")) { tipo = "autogol"; club = null; }
                    else if (Json.B(x, "penaltyKick") && Json.B(x, "scoringPlay")) tipo = "rigoreSegnato";
                    else if (Json.B(x, "penaltyKick") || (tx.Contains("penalty") && (tx.Contains("miss") || tx.Contains("saved")))) tipo = "rigoreSbagliato";
                    else if (Json.B(x, "scoringPlay")) tipo = "golFatto";
                    else if (Json.B(x, "redCard")) tipo = "espulso";
                    else if (Json.B(x, "yellowCard")) tipo = "ammonito";
                    if (tipo == null) continue; var n = MkNote(m, tipo, min, disp, club, sc); if (n != null) outl.Add(n);
                }
            return outl;
        }

        static readonly Regex ASS = new Regex(@"Assisted by ([^.]+?)(?: with | following |\.|$)");
        static readonly Regex INJ_SUB = new Regex(@"Substitution, (.+?)\. .+? replaces (.+?) because of an injury");
        static readonly Regex INJ = new Regex(@"because of an injury (.+?) \((.+?)\)");
        static readonly Regex PEN = new Regex(@"^Penalty (.+?)\. (.+?) draws a foul in the penalty area");

        public List<Note> FromSummary(object s, Match m, string sc)
        {
            var outl = new List<Note>(); var tid = new Dictionary<string, string>();
            foreach (var c in Competitors(Json.O(s, "header"))) { var t = Json.O(c, "team"); tid[Json.S(t, "id")] = ClubOf(TeamText(t), m); }
            var ke = Json.A(s, "keyEvents");
            if (ke != null) foreach (var x in ke)
                {
                    if (!Json.B(x, "scoringPlay")) continue; var a = ASS.Match(Json.S(x, "text")); if (!a.Success) continue;
                    string club = null; var tm = Json.O(x, "team"); if (tm != null) tid.TryGetValue(Json.S(tm, "id"), out club);
                    var n = MkNote(m, "assist", Min(x, "clock"), a.Groups[1].Value.Trim(), club, sc); if (n != null) outl.Add(n);
                }
            var cm = Json.A(s, "commentary");
            if (cm != null) foreach (var x in cm)
                {
                    string tx = Json.S(x, "text"); string min = Min(x, "time"); System.Text.RegularExpressions.Match r; Note n = null;
                    if ((r = INJ_SUB.Match(tx)).Success) n = MkNote(m, "infortunio", "", r.Groups[2].Value.Trim(), ClubOf(r.Groups[1].Value, m), sc);
                    else if ((r = INJ.Match(tx)).Success) n = MkNote(m, "infortunio", "", r.Groups[1].Value.Trim(), ClubOf(r.Groups[2].Value, m), sc);
                    else if ((r = PEN.Match(tx)).Success) n = MkNote(m, "rigoreAssegnato", min, r.Groups[2].Value.Trim(), ClubOf(r.Groups[1].Value, m), sc);
                    if (n != null) { if (n.key.Contains("|infortunio|")) n.text = (min == "" ? "" : min + "' ") + n.text.Substring(2); outl.Add(n); }
                }
            return outl;
        }
    }
}
