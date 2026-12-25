// Ventana de elección (22-dic-2026, pedido de el usuario para el instalador: «antes de iniciar primero le pide cómo lo va a usar,
// una ventana pequeña y con una animación bonita, si con AWS o claude.ia… Grace se conecta a lo que elige y pasa a la
// animación de GRACE»). Sale solo si config.ini dice «provider = cuenta» y todavía no hay cuenta.json, o con --cuenta.
// Aquí no se piden ni se guardan claves: lo que hay en la PC lo mira y lo prueba el programa (--cuentas, --probar-cuenta).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GraceArranque
{
    class Eleccion : Form
    {
        public const int W = 760, H = 490;
        public enum Fase { Buscando, Elegir, Perfiles, Entrando, Probando, Bien, Mal }
        static readonly Color NEO = Color.FromArgb(25, 182, 255), NEO2 = Color.FromArgb(143, 230, 255), VERDE = Color.FromArgb(25, 245, 138),
            ROJO = Color.FromArgb(255, 77, 94), TENUE = Color.FromArgb(125, 154, 180), TEXTO = Color.FromArgb(226, 244, 255);

        class Boton { public RectangleF R; public string Id; }
        readonly List<Boton> botones = new List<Boton>();
        readonly Dictionary<string, double> luces = new Dictionary<string, double>();
        readonly string carpeta, programa; readonly bool prueba, dentro; readonly float k;
        readonly Stopwatch reloj = Stopwatch.StartNew(); readonly Timer tic = new Timer();
        readonly Bitmap fondo, logo; readonly Font fTitulo, fSub, fCarta, fTexto, fChico;
        Process ayudante; string salida; double tAyudante; Action<Dictionary<string, object>> alTerminar; double tMirar = -1;
        PointF raton = new PointF(-1, -1); Point agarre; bool moviendo;
        public Fase F = Fase.Buscando; public double T, TFase; public string Mensaje = "", Elegida = "";
        public List<string[]> Perfiles = new List<string[]>();        // perfil, región
        public bool HayClaude, ClaudeDentro; public string ClaudePor = "", ClaudePlan = "", ClaudeRuta = "";
        int primero;                                                   // primer perfil a la vista
        public bool Listo;                                             // se eligió y la cuenta contestó

        public Eleccion(string carpeta, bool prueba, bool yaAbierta)
        {
            this.carpeta = carpeta; this.prueba = prueba; dentro = yaAbierta;
            programa = Path.Combine(carpeta, Ventana.PROGRAMA + ".exe");
            Text = "GRACE · Cuenta"; FormBorderStyle = FormBorderStyle.None; StartPosition = FormStartPosition.Manual; BackColor = Color.FromArgb(2, 6, 14);
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Opaque, true);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) k = Math.Max(1f, g.DpiX / 96f);
            Size = new Size((int)(W * k), (int)(H * k));
            Rectangle z = Screen.PrimaryScreen.WorkingArea;
            Location = prueba ? new Point(-6000, 80) : new Point(z.X + (z.Width - Width) / 2, z.Y + (z.Height - Height) / 2);
            if (prueba) ShowInTaskbar = false;
            using (GraphicsPath p = Redondo(new RectangleF(0, 0, Width, Height), 22 * k)) Region = new Region(p);
            // el fondo y la G se llevan a su tamaño una sola vez: estirarlos en cada cuadro costaba 30 ms
            fondo = new Bitmap((int)(W * k), (int)(H * k), PixelFormat.Format32bppPArgb); logo = new Bitmap((int)(128 * k), (int)(128 * k), PixelFormat.Format32bppPArgb);
            using (Bitmap f = Pieza("fondo.jpg")) using (Graphics g = Graphics.FromImage(fondo)) using (ImageAttributes ia = new ImageAttributes())
            {
                using (LinearGradientBrush b = new LinearGradientBrush(new Rectangle(0, 0, fondo.Width, fondo.Height), Color.FromArgb(4, 14, 28), Color.FromArgb(2, 5, 12), 90f)) g.FillRectangle(b, 0, 0, fondo.Width, fondo.Height);
                ColorMatrix m = new ColorMatrix(); m.Matrix33 = 0.16f; ia.SetColorMatrix(m); g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(f, new Rectangle(0, 0, fondo.Width, fondo.Height), 102, 0, 1395, 900, GraphicsUnit.Pixel, ia);
            }
            using (Bitmap l = Pieza("logo.png")) using (Graphics g = Graphics.FromImage(logo)) { g.InterpolationMode = InterpolationMode.HighQualityBicubic; g.DrawImage(l, 0, 0, logo.Width, logo.Height); }
            string[] tit = { "Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI" }, txt = { "Segoe UI", "Tahoma" };
            fTitulo = Letra(tit, 27, FontStyle.Bold); fCarta = Letra(tit, 24, FontStyle.Bold);
            fSub = Letra(txt, 14.5f, FontStyle.Regular); fTexto = Letra(txt, 14, FontStyle.Regular); fChico = Letra(txt, 12.5f, FontStyle.Regular);
            tic.Interval = 25; tic.Tick += delegate { Latido(); };
            KeyPreview = true;
        }

        protected override bool ShowWithoutActivation { get { return prueba; } }
        protected override CreateParams CreateParams { get { CreateParams c = base.CreateParams; if (prueba) c.ExStyle |= 0x08000080; return c; } }
        protected override void OnShown(EventArgs e) { base.OnShown(e); tic.Start(); if (F == Fase.Buscando) Buscar(); if (!prueba) Activate(); }
        protected override void OnFormClosed(FormClosedEventArgs e) { tic.Stop(); try { if (ayudante != null && !ayudante.HasExited) ayudante.Kill(); } catch { } base.OnFormClosed(e); }

        static Bitmap Pieza(string n) { using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(n)) using (Image i = Image.FromStream(s)) return new Bitmap(i); }
        static Font Letra(string[] ns, float px, FontStyle st)
        {
            foreach (string n in ns) try { using (FontFamily f = new FontFamily(n)) return new Font(f, px, st, GraphicsUnit.Pixel); } catch { }
            return new Font(FontFamily.GenericSansSerif, px, st, GraphicsUnit.Pixel);
        }
        static double Suave(double x) { x = Math.Max(0, Math.Min(1, x)); return x * x * (3 - 2 * x); }
        static Color A(Color c, double a) { return Color.FromArgb((int)(255 * Math.Max(0, Math.Min(1, a))), c); }
        static GraphicsPath Redondo(RectangleF r, float q)
        {
            GraphicsPath p = new GraphicsPath(); float d = q * 2;
            p.AddArc(r.X, r.Y, d, d, 180, 90); p.AddArc(r.Right - d, r.Y, d, d, 270, 90); p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90); p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure(); return p;
        }

        // ───────────────────────── cuentas ─────────────────────────
        public static bool Falta(string carpeta)
        {
            try
            {
                return !File.Exists(Path.Combine(carpeta, "cuenta.json"))
                    && Regex.IsMatch(File.ReadAllText(Path.Combine(carpeta, "config.ini")), @"^\s*provider\s*=\s*cuenta\s*$", RegexOptions.IgnoreCase | RegexOptions.Multiline);
            }
            catch { return false; }
        }

        void Ir(Fase f, string mensaje) { F = f; TFase = T; Mensaje = mensaje ?? ""; luces.Clear(); }

        void Pedir(string argumentos, Action<Dictionary<string, object>> luego)
        {
            salida = Path.Combine(Path.GetTempPath(), "grace_cuenta_" + Guid.NewGuid().ToString("N") + ".json");
            alTerminar = luego; tAyudante = T;
            try
            {
                ProcessStartInfo si = new ProcessStartInfo(programa, argumentos.Replace("{salida}", "\"" + salida + "\""));
                si.WorkingDirectory = carpeta; si.UseShellExecute = false; si.CreateNoWindow = true;
                ayudante = Process.Start(si);
            }
            catch { ayudante = null; alTerminar = null; Ir(Fase.Mal, "No pude abrir el programa de Grace. Vuelve a instalarlo."); }
        }

        void Atender()
        {
            if (alTerminar == null) return;
            bool fin = ayudante == null || ayudante.HasExited;
            if (!fin && T - tAyudante < 120) return;
            Dictionary<string, object> d = null;
            try { if (File.Exists(salida)) { d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(salida, Encoding.UTF8)); File.Delete(salida); } } catch { }
            if (!fin) try { ayudante.Kill(); } catch { }
            Action<Dictionary<string, object>> a = alTerminar; alTerminar = null; ayudante = null;
            a(d);
        }

        static string Dato(Dictionary<string, object> d, string c) { object v; return d != null && d.TryGetValue(c, out v) && v != null ? v.ToString() : ""; }

        void Buscar() { Pedir("--cuentas {salida}", delegate(Dictionary<string, object> d) { Leer(d); Ir(Fase.Elegir, d == null ? "No pude mirar las cuentas de esta PC. Prueba a abrir a Grace otra vez." : ""); }); }

        void Leer(Dictionary<string, object> d)
        {
            Perfiles.Clear(); HayClaude = ClaudeDentro = false;
            object v;
            if (d != null && d.TryGetValue("aws", out v) && v is System.Collections.IEnumerable)
                foreach (object x in (System.Collections.IEnumerable)v) { Dictionary<string, object> p = x as Dictionary<string, object>; if (p != null) Perfiles.Add(new[] { Dato(p, "perfil"), Dato(p, "region") }); }
            if (d != null && d.TryGetValue("claude", out v) && v is Dictionary<string, object>)
            {
                Dictionary<string, object> c = (Dictionary<string, object>)v;
                HayClaude = true; ClaudeDentro = Dato(c, "iniciada") == "True"; ClaudePor = Dato(c, "por"); ClaudePlan = Dato(c, "plan"); ClaudeRuta = Dato(c, "ruta");
            }
        }

        void Pulsar(string id)
        {
            if (id == "cerrar") { Close(); return; }
            if (id == "volver") { Ir(Fase.Elegir, ""); return; }
            if (id == "aws")
            {
                if (Perfiles.Count == 0) Ir(Fase.Mal, "No encontré AWS en esta PC. Configúralo con «aws configure» y vuelve a abrir a Grace.");
                else if (Perfiles.Count == 1) Probar("aws", 0); else { primero = 0; Ir(Fase.Perfiles, ""); }
            }
            else if (id == "claude")
            {
                if (!HayClaude) Ir(Fase.Mal, "Claude Code no está instalado en esta PC. Instálalo desde claude.com/claude-code y vuelve a abrir a Grace.");
                else if (!ClaudeDentro) Entrar(); else Probar("claude_code", 0);
            }
            else if (id == "entrar") Entrar();
            else if (id == "mas") primero = Math.Min(Math.Max(0, Perfiles.Count - 4), primero + 1);
            else if (id == "menos") primero = Math.Max(0, primero - 1);
            else if (id.StartsWith("p")) Probar("aws", int.Parse(id.Substring(1)));
        }

        // El inicio de sesión lo hace Claude Code en su propia ventana y en su página; aquí solo se espera a que termine.
        void Entrar()
        {
            try
            {
                ProcessStartInfo si = new ProcessStartInfo(ClaudeRuta, "auth login --claudeai"); si.UseShellExecute = false;
                List<string> fuera = new List<string>();
                foreach (string n in si.EnvironmentVariables.Keys) if (Regex.IsMatch(n, "^(claude_code_use_|anthropic_|aws_|claudecode$|claude_code_)", RegexOptions.IgnoreCase)) fuera.Add(n);
                foreach (string n in fuera) si.EnvironmentVariables.Remove(n);
                if (!prueba) Process.Start(si);
                tMirar = T + 5; Ir(Fase.Entrando, "Se abrió Claude Code: inicia sesión con tu cuenta y vuelve aquí.");
            }
            catch { Ir(Fase.Mal, "No pude abrir el inicio de sesión de Claude Code."); }
        }

        void MirarEntrada()
        {
            if (F != Fase.Entrando || alTerminar != null || tMirar < 0 || T < tMirar) return;
            Pedir("--cuentas {salida}", delegate(Dictionary<string, object> d)
            {
                if (F != Fase.Entrando) return;
                Leer(d); tMirar = T + 4;
                if (ClaudeDentro && ClaudePor != "bedrock") Probar("claude_code", 0);
            });
        }

        void Probar(string tipo, int n)
        {
            Dictionary<string, object> c = new Dictionary<string, object>(); c["tipo"] = tipo;
            if (tipo == "aws") { c["perfil"] = Perfiles[n][0]; c["region"] = Perfiles[n][1]; } else c["ruta"] = ClaudeRuta;
            Elegida = tipo == "aws" ? "AWS" : "Claude Code";
            string dato = new JavaScriptSerializer().Serialize(c), temporal = Path.Combine(Path.GetTempPath(), "grace_elegida_" + Guid.NewGuid().ToString("N") + ".json");
            try { File.WriteAllText(temporal, dato, new UTF8Encoding(false)); } catch { }
            Ir(Fase.Probando, "Conectando a Grace con " + Elegida + "…");
            Pedir("--probar-cuenta \"" + temporal + "\" {salida}", delegate(Dictionary<string, object> r)
            {
                try { File.Delete(temporal); } catch { }
                if (Dato(r, "ok") != "True") { string m = Dato(r, "motivo"); Ir(Fase.Mal, m == "" ? "La cuenta no contestó. Prueba otra vez." : m); return; }
                try { File.WriteAllText(Path.Combine(carpeta, "cuenta.json"), dato, new UTF8Encoding(false)); }
                catch { Ir(Fase.Mal, "No pude guardar la elección en la carpeta de Grace."); return; }
                Listo = true; Ir(Fase.Bien, dentro ? "Listo. Grace usará " + Elegida + " la próxima vez que la abras." : "Grace quedó conectada con " + Elegida);
            });
        }

        void Latido()
        {
            T = reloj.Elapsed.TotalSeconds;
            Atender(); MirarEntrada();
            if (F == Fase.Bien && T - TFase > (dentro ? 3.2 : 1.7)) { Close(); return; }
            foreach (Boton b in botones)
            {
                double l; luces.TryGetValue(b.Id, out l);
                luces[b.Id] = l + ((b.R.Contains(raton) ? 1 : 0) - l) * 0.22;
            }
            // en la prueba la ventana está fuera de la pantalla y Windows no la pinta: se pinta aparte para que haya botones
            if (prueba) using (Bitmap b = new Bitmap(W, H)) using (Graphics g = Graphics.FromImage(b)) Pintar(g);
            Invalidate();
        }

        // ───────────────────────── dibujo ─────────────────────────
        protected override void OnPaint(PaintEventArgs e) { e.Graphics.ScaleTransform(k, k); Pintar(e.Graphics); }

        void Centro(Graphics g, string s, Font f, Color c, RectangleF r)
        {
            using (StringFormat sf = new StringFormat()) using (SolidBrush b = new SolidBrush(c)) { sf.Alignment = StringAlignment.Center; sf.LineAlignment = StringAlignment.Center; g.DrawString(s, f, b, r, sf); }
        }

        double Zona(string id, RectangleF r) { Boton b = new Boton(); b.R = r; b.Id = id; botones.Add(b); double l; luces.TryGetValue(id, out l); return l; }

        static void Halo(Graphics g, float cx, float cy, float r, Color c, double a)
        {
            using (GraphicsPath p = new GraphicsPath())
            {
                p.AddEllipse(cx - r, cy - r, r * 2, r * 2);
                using (PathGradientBrush b = new PathGradientBrush(p)) { b.CenterColor = A(c, a); b.SurroundColors = new[] { A(c, 0) }; b.FocusScales = new PointF(0.05f, 0.05f); g.FillPath(b, p); }
            }
        }

        public void Pintar(Graphics g)
        {
            botones.Clear();
            g.SmoothingMode = SmoothingMode.AntiAlias; g.InterpolationMode = InterpolationMode.HighQualityBilinear; g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.CompositingMode = CompositingMode.SourceCopy; g.DrawImage(fondo, 0, 0, W, H); g.CompositingMode = CompositingMode.SourceOver;
            Color tono = F == Fase.Bien ? VERDE : F == Fase.Mal ? ROJO : NEO;
            double entra = Suave(T / 0.6), late = 0.5 + 0.5 * Math.Sin(T * 2.2);
            // la G, con su resplandor y un aro que gira (rápido mientras busca o conecta)
            bool gira = F == Fase.Buscando || F == Fase.Probando || F == Fase.Entrando;
            float cy = 96, lado = (float)(118 + 10 * entra);
            Halo(g, W / 2f, cy, 150, tono, (0.20 + 0.12 * late) * entra);
            g.DrawImage(logo, W / 2f - lado / 2, cy - lado / 2, lado, lado);
            double v = gira ? 260 : 40;
            for (int i = 0; i < 2; i++)
                using (Pen p = new Pen(A(i == 0 ? tono : NEO2, (gira ? 0.9 : 0.35) * entra), i == 0 ? 2.6f : 1.3f)) { p.StartCap = p.EndCap = LineCap.Round; float r = 76 + i * 8; g.DrawArc(p, W / 2f - r, cy - r, r * 2, r * 2, (float)((i == 0 ? 1 : -0.7) * T * v % 360), i == 0 ? 80 : 45); }
            string titulo = F == Fase.Bien ? "¡CONECTADA!" : F == Fase.Mal ? "NO SE PUDO" : F == Fase.Perfiles ? "¿CUÁL PERFIL DE AWS?" : F == Fase.Probando ? "CONECTANDO" : F == Fase.Entrando ? "INICIA SESIÓN" : "¿CON QUÉ VA A PENSAR GRACE?";
            string sub = F == Fase.Buscando ? "Mirando qué tienes iniciado en esta PC…" : F == Fase.Elegir ? (Mensaje != "" ? Mensaje : "Elige la cuenta que ya tienes en esta PC") : F == Fase.Perfiles ? "El uso se cobra a la cuenta que elijas" : "";
            Centro(g, titulo, fTitulo, A(F == Fase.Bien ? VERDE : F == Fase.Mal ? ROJO : TEXTO, entra), new RectangleF(0, 188, W, 36));
            if (sub != "") Centro(g, sub, fSub, A(TENUE, entra), new RectangleF(30, 222, W - 60, 24));

            if (F == Fase.Buscando || F == Fase.Elegir)
            {
                Carta(g, 0, "aws", "AWS", "Amazon Bedrock", F == Fase.Buscando ? null : Perfiles.Count == 0 ? "No está en esta PC" : Perfiles.Count == 1 ? "Listo · perfil " + Perfiles[0][0] : "Listo · " + Perfiles.Count + " perfiles", Perfiles.Count > 0);
                string plan = ClaudePlan == "" ? "" : " · plan " + char.ToUpper(ClaudePlan[0]) + ClaudePlan.Substring(1);
                Carta(g, 1, "claude", "CLAUDE CODE", "Tu cuenta de Claude.ai", F == Fase.Buscando ? null : !HayClaude ? "No está en esta PC" : !ClaudeDentro ? "Falta iniciar sesión" : ClaudePor == "bedrock" ? "Listo · hoy usa tu AWS" : "Listo" + plan, HayClaude && ClaudeDentro);
                if (F == Fase.Elegir && HayClaude && ClaudeDentro && ClaudePor == "bedrock") Enlace(g, "entrar", "Entrar con mi plan de Claude.ai  ›", 442);
            }
            else if (F == Fase.Perfiles)
            {
                int n = Math.Min(4, Perfiles.Count); float y0 = 256;
                for (int i = 0; i < n; i++)
                {
                    int q = primero + i; RectangleF r = new RectangleF(190, y0 + i * 43, 380, 36); double ap = Suave((T - TFase - i * 0.06) / 0.3), l = Zona("p" + q, r);
                    using (GraphicsPath p = Redondo(r, 11)) { using (SolidBrush b = new SolidBrush(A(Color.FromArgb(10, 40, 66), (0.75 + 0.25 * l) * ap))) g.FillPath(b, p); using (Pen pe = new Pen(A(NEO, (0.35 + 0.65 * l) * ap), (float)(1.2 + l))) g.DrawPath(pe, p); }
                    Centro(g, Perfiles[q][0], fTexto, A(l > 0.4 ? Color.White : TEXTO, ap), r);
                }
                if (primero > 0) Enlace(g, "menos", "▲", 300, 590); if (primero + 4 < Perfiles.Count) Enlace(g, "mas", "▼", 390, 590);
                Enlace(g, "volver", "‹  Volver", 442);
            }
            else
            {
                Centro(g, Mensaje, fSub, F == Fase.Bien ? TEXTO : A(TEXTO, 0.92), new RectangleF(110, 232, W - 220, 80));
                if (F == Fase.Probando || F == Fase.Entrando) Barra(g);
                if (F == Fase.Mal || F == Fase.Entrando)
                {
                    RectangleF r = new RectangleF(W / 2f - 95, 372, 190, 42); double l = Zona("volver", r);
                    using (GraphicsPath p = Redondo(r, 13)) { using (SolidBrush b = new SolidBrush(A(NEO, 0.12 + 0.25 * l))) g.FillPath(b, p); using (Pen pe = new Pen(A(NEO, 0.6 + 0.4 * l), 1.6f)) g.DrawPath(pe, p); }
                    Centro(g, "ELEGIR OTRA VEZ", fTexto, Color.White, r);
                }
                if (F == Fase.Bien) { double p = Suave((T - TFase) / 0.45); using (Pen pe = new Pen(VERDE, 6)) { pe.StartCap = pe.EndCap = LineCap.Round; pe.LineJoin = LineJoin.Round; Visto(g, pe, W / 2f, 350, p); } }
            }
            Centro(g, "Grace no guarda tus claves: usa la sesión que ya tienes en la PC", fChico, A(TENUE, 0.7 * entra), new RectangleF(0, 462, W, 20));
            // el dibujo del bróker, arriba a la izquierda
            using (ImageAttributes ia = new ImageAttributes()) { ColorMatrix m = new ColorMatrix(); m.Matrix33 = (float)entra; ia.SetColorMatrix(m); g.DrawImage(Marca.De(T), new Rectangle(40, 24, 128, 128), 0, 0, Marca.LADO, Marca.LADO, GraphicsUnit.Pixel, ia); }
            Centro(g, Marca.Nombre, fChico, A(Color.FromArgb((Marca.Tono.R + 255) / 2, (Marca.Tono.G + 255) / 2, (Marca.Tono.B + 255) / 2), entra), new RectangleF(24, 146, 160, 20));
            // cerrar
            RectangleF x = new RectangleF(W - 46, 12, 32, 32); double lx = Zona("cerrar", x);
            using (Pen pe = new Pen(A(lx > 0.3 ? ROJO : TENUE, 0.7 + 0.3 * lx), 2f)) { g.DrawLine(pe, x.X + 10, x.Y + 10, x.Right - 10, x.Bottom - 10); g.DrawLine(pe, x.Right - 10, x.Y + 10, x.X + 10, x.Bottom - 10); }
            Borde(g, tono, entra);
        }

        void Carta(Graphics g, int n, string id, string nombre, string que, string estado, bool lista)
        {
            double ap = Suave((T - 0.25 - n * 0.14) / 0.55); if (ap <= 0) return;
            RectangleF r = new RectangleF(60 + n * 330, 262 + (float)(26 * (1 - ap)), 310, 166);
            double l = estado == null ? 0 : Zona(id, r);
            r.Y -= (float)(5 * l); Color c = lista ? NEO : TENUE;
            if (l > 0.02) Halo(g, r.X + r.Width / 2, r.Y + r.Height / 2, 210, c, 0.22 * l);
            using (GraphicsPath p = Redondo(r, 18))
            {
                using (LinearGradientBrush b = new LinearGradientBrush(r, A(Color.FromArgb(14, 52, 84), (0.72 + 0.2 * l) * ap), A(Color.FromArgb(5, 18, 34), 0.9 * ap), 70f)) g.FillPath(b, p);
                if (estado == null)                                     // un brillo que pasa mientras busca
                {
                    Region antes = g.Clip; g.SetClip(p, CombineMode.Intersect); float bx = r.X - 120 + (float)(((T * 0.7 + n * 0.25) % 1) * (r.Width + 240));
                    using (LinearGradientBrush b = new LinearGradientBrush(new RectangleF(bx - 61, r.Y, 122, r.Height), A(NEO, 0), A(NEO, 0), 0f)) { ColorBlend cb = new ColorBlend(3); cb.Colors = new[] { A(NEO, 0), A(NEO, 0.18 * ap), A(NEO, 0) }; cb.Positions = new[] { 0f, 0.5f, 1f }; b.InterpolationColors = cb; g.FillRectangle(b, bx - 60, r.Y, 120, r.Height); }
                    g.Clip = antes;
                }
                using (Pen pe = new Pen(A(c, (0.4 + 0.6 * l) * ap), (float)(1.4 + 1.2 * l))) g.DrawPath(pe, p);
            }
            float cx = r.X + r.Width / 2, iy = r.Y + 40;
            using (Pen pe = new Pen(A(l > 0.4 ? Color.White : NEO2, (lista || estado == null ? 1 : 0.55) * ap), 2.4f))
            {
                pe.StartCap = pe.EndCap = LineCap.Round; pe.LineJoin = LineJoin.Round;
                if (n == 0) using (GraphicsPath p = new GraphicsPath()) { p.AddArc(cx - 27, iy - 6, 22, 22, 90, 180); p.AddArc(cx - 17, iy - 20, 30, 30, 195, 130); p.AddArc(cx + 5, iy - 8, 24, 24, 270, 180); p.CloseFigure(); g.DrawPath(pe, p); }      // nube
                else { g.DrawLines(pe, new[] { new PointF(cx - 24, iy - 13), new PointF(cx - 8, iy + 1), new PointF(cx - 24, iy + 15) }); double pa = (T * 1.4) % 1 < 0.55 ? 1 : 0.25; using (Pen q = new Pen(A(pe.Color, pa * ap), 2.8f)) g.DrawLine(q, cx + 1, iy + 15, cx + 24, iy + 15); }   // consola
            }
            Centro(g, nombre, fCarta, A(Color.White, (lista || estado == null ? 1 : 0.75) * ap), new RectangleF(r.X, r.Y + 68, r.Width, 32));
            Centro(g, que, fTexto, A(TENUE, ap), new RectangleF(r.X, r.Y + 98, r.Width, 22));
            if (estado != null) Centro(g, "●  " + estado, fTexto, A(lista ? VERDE : Color.FromArgb(255, 190, 90), ap), new RectangleF(r.X, r.Y + 128, r.Width, 22));
        }

        void Enlace(Graphics g, string id, string s, float y) { Enlace(g, id, s, y, W / 2f); }
        void Enlace(Graphics g, string id, string s, float y, float cx) { SizeF t = g.MeasureString(s, fTexto); RectangleF r = new RectangleF(cx - t.Width / 2 - 10, y - 12, t.Width + 20, 24); double l = Zona(id, r); Centro(g, s, fTexto, A(l > 0.4 ? Color.White : NEO2, 0.8 + 0.2 * l), r); }

        void Barra(Graphics g)
        {
            RectangleF r = new RectangleF(W / 2f - 150, 330, 300, 5); using (GraphicsPath p = Redondo(r, 2.4f)) using (SolidBrush b = new SolidBrush(A(NEO, 0.16))) g.FillPath(b, p);
            double q = 0.5 - 0.5 * Math.Cos(T * 2.6); using (GraphicsPath p = Redondo(new RectangleF(r.X + (float)(q * 210), r.Y, 90, 5), 2.4f)) using (SolidBrush b = new SolidBrush(NEO2)) g.FillPath(b, p);
            Halo(g, r.X + (float)(q * 210) + 45, r.Y + 2, 40, NEO, 0.4);
        }

        static void Visto(Graphics g, Pen pe, float cx, float cy, double p)
        {
            PointF a = new PointF(cx - 28, cy + 2), b = new PointF(cx - 8, cy + 22), c = new PointF(cx + 32, cy - 22);
            if (p < 0.4) g.DrawLine(pe, a, new PointF((float)(a.X + (b.X - a.X) * p / 0.4 + 0.01), (float)(a.Y + (b.Y - a.Y) * p / 0.4)));
            else { double q = (p - 0.4) / 0.6; g.DrawLines(pe, new[] { a, b, new PointF((float)(b.X + (c.X - b.X) * q + 0.01), (float)(b.Y + (c.Y - b.Y) * q)) }); }
        }

        // el borde, con una luz que lo recorre
        void Borde(Graphics g, Color c, double entra)
        {
            using (GraphicsPath p = Redondo(new RectangleF(1.5f, 1.5f, W - 3, H - 3), 20.5f))
            {
                using (Pen pe = new Pen(A(c, 0.35 * entra), 1.6f)) g.DrawPath(pe, p);
                p.Flatten(); PointF[] q = p.PathPoints; double largo = 0; for (int i = 0; i < q.Length; i++) largo += D(q[i], q[(i + 1) % q.Length]);
                for (int s = 0; s < 2; s++) { double ini = (T * 0.12 + s * 0.5) % 1 * largo; for (int j = 0; j < 26; j++) { PointF u = En(q, (ini + j * 7) % largo), w = En(q, (ini + j * 7 + 7) % largo); using (Pen pe = new Pen(A(NEO2, j / 26.0 * entra), 2.6f)) g.DrawLine(pe, u, w); } }
            }
        }
        static double D(PointF a, PointF b) { return Math.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Y - b.Y) * (a.Y - b.Y)); }
        static PointF En(PointF[] q, double d) { for (int i = 0; ; i = (i + 1) % q.Length) { PointF a = q[i], b = q[(i + 1) % q.Length]; double l = D(a, b); if (d <= l && l > 0) { float t = (float)(d / l); return new PointF(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t); } d -= l; } }

        // ───────────────────────── ratón ─────────────────────────
        protected override void OnMouseMove(MouseEventArgs e)
        {
            raton = new PointF(e.X / k, e.Y / k);
            if (moviendo) { Location = new Point(Location.X + e.X - agarre.X, Location.Y + e.Y - agarre.Y); return; }
            bool s = false; foreach (Boton b in botones) s |= b.R.Contains(raton);
            Cursor = s ? Cursors.Hand : Cursors.Default;
        }
        protected override void OnMouseLeave(EventArgs e) { raton = new PointF(-1, -1); }
        protected override void OnMouseUp(MouseEventArgs e) { moviendo = false; }
        protected override void OnMouseWheel(MouseEventArgs e) { if (F == Fase.Perfiles) Pulsar(e.Delta < 0 ? "mas" : "menos"); }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button != MouseButtons.Left) return;
            PointF p = new PointF(e.X / k, e.Y / k);
            for (int i = botones.Count - 1; i >= 0; i--) if (botones[i].R.Contains(p)) { Pulsar(botones[i].Id); return; }
            moviendo = true; agarre = e.Location;
        }
        protected override void OnKeyDown(KeyEventArgs e) { if (e.KeyCode == Keys.Escape) Close(); }

        // cuadros sueltos para revisar el dibujo sin abrir ninguna ventana:  --fotos-cuenta <carpeta>
        public static int Fotos(string dir)
        {
            Directory.CreateDirectory(dir);
            Eleccion v = new Eleccion(AppDomain.CurrentDomain.BaseDirectory, true, false);
            Action<string, Fase, string> foto = delegate(string n, Fase f, string m)
            {
                v.F = f; v.Mensaje = m; v.T = 5; v.TFase = 3;
                using (Bitmap b = new Bitmap(W, H)) { using (Graphics g = Graphics.FromImage(b)) v.Pintar(g); b.Save(Path.Combine(dir, n + ".png"), ImageFormat.Png); }
            };
            foto("1_buscando", Fase.Buscando, "");
            v.Perfiles.Add(new[] { "trabajo", "us-east-1" }); v.HayClaude = true; v.luces["aws"] = 1; foto("2_elegir", Fase.Elegir, "");
            v.luces.Clear(); v.ClaudeDentro = true; v.ClaudePor = "bedrock"; for (int i = 2; i < 6; i++) v.Perfiles.Add(new[] { "perfil-" + i, "us-east-1" }); foto("3_elegir_varios", Fase.Elegir, "");
            foto("4_perfiles", Fase.Perfiles, ""); foto("5_probando", Fase.Probando, "Conectando a Grace con AWS…"); foto("6_entrando", Fase.Entrando, "Se abrió Claude Code: inicia sesión con tu cuenta y vuelve aquí.");
            foto("7_bien", Fase.Bien, "Grace quedó conectada con AWS"); foto("8_mal", Fase.Mal, "Ese perfil entra a AWS, pero no tiene permiso para usar Claude (Bedrock).");
            Stopwatch sw = Stopwatch.StartNew(); using (Bitmap b = new Bitmap(W, H, PixelFormat.Format32bppPArgb)) using (Graphics g = Graphics.FromImage(b)) { v.F = Fase.Elegir; for (int i = 0; i < 30; i++) { v.T += 0.03; v.Pintar(g); } }
            File.WriteAllText(Path.Combine(dir, "ms.txt"), (sw.ElapsedMilliseconds / 30.0).ToString("0.0") + " ms por cuadro");
            return 0;
        }
    }
}
