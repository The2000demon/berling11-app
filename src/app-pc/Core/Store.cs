using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace FantaAI
{
    /// <summary>
    /// File dell'app e download (come Store.java dell'APK). Solo HTTPS, solo host previsti, e ogni file del
    /// repository è accettato solo se il suo SHA-256 è nel manifest firmato con la chiave di FantaAI (ECDSA P-256).
    /// </summary>
    public static class Store
    {
        public const string BASE = "https://raw.githubusercontent.com/The2000demon/berling11-app/main/";
        public const string ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/";
        public const string NEWS = "https://news.google.com/rss/search?";
        const string PUB = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEXmNb98lD73J4grY6S9x6GZQhj75rP+cchfuuvDtvXgCYqo9FsR6l91YQOcA+NDQtKXCXOoSBSrHCsOLrmEpxFw==";
        public const int MAX = 8 * 1024 * 1024;
        const string FC_SIGN = "https://www.fantacalcio.it/api/v1/SignedUri";
        const string FC_DAT = "https://api.fantacalcio.it/v1/st/";
        static readonly Regex FC_OK = new Regex(@"^https://api\.fantacalcio\.it/v1/st/[0-9]{1,3}/matches/live/[0-9]{1,2}\.dat\?[A-Za-z0-9=&_~.%-]+$");

        /// <summary>Cartella dati: %LOCALAPPDATA%\FantaAI (sovrascrivibile per i test).</summary>
        public static string Dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FantaAI");
        static readonly object lk = new object();

        static Store()
        {
            try { ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12; } catch { }
        }

        public static bool Allowed(string url) { return url.StartsWith(ESPN) || url.StartsWith(BASE) || url.StartsWith(NEWS) || FC_OK.IsMatch(url); }

        public static byte[] HttpBytes(string url, int max, string method = "GET", byte[] body = null, bool check = true)
        {
            if (check && !Allowed(url)) throw new IOException("indirizzo non consentito");
            var r = (HttpWebRequest)WebRequest.Create(url);
            r.AllowAutoRedirect = false; r.Timeout = 15000; r.ReadWriteTimeout = 30000; r.UserAgent = "FantaAI";
            r.AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate; r.Method = method;
            if (body != null) { r.ContentType = "application/json"; r.ContentLength = body.Length; using (var o = r.GetRequestStream()) o.Write(body, 0, body.Length); }
            try
            {
                using (var resp = (HttpWebResponse)r.GetResponse())
                {
                    if ((int)resp.StatusCode != 200) throw new IOException("HTTP " + (int)resp.StatusCode);
                    using (var s = resp.GetResponseStream()) return ReadMax(s, max);
                }
            }
            catch (WebException e) { var hr = e.Response as HttpWebResponse; throw new IOException(hr != null ? "HTTP " + (int)hr.StatusCode : e.Message); }
        }

        static byte[] ReadMax(Stream s, int max)
        {
            var ms = new MemoryStream(); var b = new byte[16384]; int n;
            while ((n = s.Read(b, 0, b.Length)) > 0) { ms.Write(b, 0, n); if (ms.Length > max) throw new IOException("risposta troppo grande"); }
            return ms.ToArray();
        }

        public static string Http(string url) { return Encoding.UTF8.GetString(HttpBytes(url, MAX)); }

        /// <summary>Voti live di Fantacalcio.it: indirizzo firmato e poi il file .dat (base64).</summary>
        public static string FcLive(int season, int mw)
        {
            if (season < 1 || season > 999 || mw < 1 || mw > 38) throw new IOException("parametri");
            string res = FC_DAT + season + "/matches/live/" + mw + ".dat";
            byte[] body = Encoding.UTF8.GetBytes("{\"resourcesUri\":[" + Json.Quote(res) + "]}");
            var j = Json.Parse(Encoding.UTF8.GetString(HttpBytes(FC_SIGN, 65536, "POST", body, false)));
            string su = Json.S(((List<object>)Json.O(j, res)["resources"])[0], "signedUri");
            if (!FC_OK.IsMatch(su)) throw new IOException("indirizzo non consentito");
            return Convert.ToBase64String(HttpBytes(su, 1 << 20));
        }

        public static string Sha256(byte[] b)
        {
            using (var h = SHA256.Create()) { var sb = new StringBuilder(); foreach (var x in h.ComputeHash(b)) sb.Append(x.ToString("x2")); return sb.ToString(); }
        }

        /// <summary>Firma Java (DER) → formato r||s di .NET.</summary>
        static byte[] DerToP1363(byte[] der)
        {
            int i = 0; if (der[i++] != 0x30) throw new CryptographicException("firma");
            if ((der[i] & 0x80) != 0) i += 1 + (der[i] & 0x7f); else i++;
            var outp = new byte[64];
            for (int part = 0; part < 2; part++)
            {
                if (der[i++] != 0x02) throw new CryptographicException("firma");
                int len = der[i++]; int st = i; i += len;
                while (len > 32 && der[st] == 0) { st++; len--; }
                if (len > 32) throw new CryptographicException("firma");
                Buffer.BlockCopy(der, st, outp, part * 32 + (32 - len), len);
            }
            return outp;
        }

        public static bool Verify(byte[] data, byte[] derSig)
        {
            byte[] spki = Convert.FromBase64String(PUB); // ultimi 65 byte = 04 | X | Y
            var p = new ECParameters { Curve = ECCurve.NamedCurves.nistP256, Q = new ECPoint { X = new byte[32], Y = new byte[32] } };
            Buffer.BlockCopy(spki, spki.Length - 64, p.Q.X, 0, 32); Buffer.BlockCopy(spki, spki.Length - 32, p.Q.Y, 0, 32);
            using (var k = ECDsa.Create(p)) return k.VerifyData(data, DerToP1363(derSig), HashAlgorithmName.SHA256);
        }

        static object man; static DateTime manAt;

        /// <summary>Manifest firmato e verificato; rifiuta firme errate e versioni più vecchie di quella già accettata.</summary>
        public static object Manifest(bool force)
        {
            lock (lk)
            {
                if (!force && man != null && (DateTime.UtcNow - manAt).TotalSeconds < 60) return man;
                string t = "?t=" + DateTime.UtcNow.Ticks;
                byte[] m = HttpBytes(BASE + "manifest.json" + t, 65536);
                byte[] sig = Convert.FromBase64String(Encoding.ASCII.GetString(HttpBytes(BASE + "manifest.sig" + t, 4096)).Trim());
                if (!Verify(m, sig)) throw new CryptographicException("firma non valida");
                var j = Json.Parse(Encoding.UTF8.GetString(m));
                long last = 0; long.TryParse(Read("mv.txt") ?? "0", out last);
                if (Json.L(j, "v") < last) throw new CryptographicException("manifest più vecchio");
                Write("mv.txt", Encoding.ASCII.GetBytes(Json.L(j, "v").ToString()));
                man = j; manAt = DateTime.UtcNow; return j;
            }
        }

        public static byte[] FetchVerified(string path, int max)
        {
            if (!Regex.IsMatch(path, "^[A-Za-z0-9_./-]+$") || path.Contains("..")) throw new CryptographicException("percorso non valido");
            for (int i = 0; i < 2; i++)
            {
                var m = Manifest(i > 0); string want = Json.S(Json.O(m, "files"), path);
                if (want == "") throw new CryptographicException("file non firmato: " + path);
                byte[] b = HttpBytes(BASE + path + "?t=" + DateTime.UtcNow.Ticks, max);
                if (Sha256(b) == want) return b;
            }
            throw new CryptographicException("hash non valido: " + path);
        }

        public static string P(string name) { return Path.Combine(Dir, name); }
        public static string Read(string name) { try { var f = P(name); return File.Exists(f) ? File.ReadAllText(f, Encoding.UTF8) : null; } catch { return null; } }
        public static void Write(string name, byte[] b)
        {
            Directory.CreateDirectory(Dir); string f = P(name), t = f + ".tmp";
            File.WriteAllBytes(t, b); if (File.Exists(f)) File.Replace(t, f, null); else File.Move(t, f);
        }

        /// <summary>Copia di partenza della pagina e dei dati, inclusa nell'exe.</summary>
        public static Func<string, byte[]> Bundled = n => null;

        public static object AppData()
        {
            try { var s = Read("app.json"); if (s != null) return Json.Parse(s); } catch { }
            try { var b = Bundled("app.json"); if (b != null) return Json.Parse(Encoding.UTF8.GetString(b)); } catch { }
            return new Dictionary<string, object>();
        }

        public static byte[] Page()
        {
            try { var f = P("index.html"); if (File.Exists(f)) return File.ReadAllBytes(f); } catch { }
            return Bundled("index.html") ?? Encoding.UTF8.GetBytes("<meta charset=utf-8><body style='font-family:sans-serif;background:#0b1a12;color:#fff;padding:40px'>Serve la connessione a internet per il primo avvio di FantaBussola.");
        }

        /// <summary>Scarica pagina e dati nuovi (verificati) se la versione online è più recente. true = aggiornato.</summary>
        public static bool Update()
        {
            try
            {
                lock (lk)
                {
                    byte[] aj = FetchVerified("app.json", 1 << 20); var nu = Json.Parse(Encoding.UTF8.GetString(aj));
                    if (Json.L(nu, "v") <= Json.L(AppData(), "v")) return false;
                    byte[] html = FetchVerified("index.html", MAX);
                    Write("index.html", html); Write("app.json", aj); return true;
                }
            }
            catch { return false; }
        }

        public static string Ctx() { return Read("ctx.json") ?? ""; }
        public static void SetCtx(string j) { Write("ctx.json", Encoding.UTF8.GetBytes(j ?? "")); }
    }
}
