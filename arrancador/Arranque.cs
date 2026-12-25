// Arrancador de GRACE (17-dic-2026, pedido de el usuario: «¿No se le puede poner una animación mientras abre GRACE?»).
// Es lo que se abre con doble clic: aparece al instante, lanza el programa de verdad (GRACEDING_programa.exe,
// en esta misma carpeta) y mientras ese carga muestra la animación; la lista se va marcando con lo que el
// programa escribe en bot.log. Cuando Grace está lista, la pantalla se parte como una compuerta y queda la ventana.
// Nunca estorba: Esc o «SALTAR» la quitan, y si el programa no llega a «lista» se abre sola igual.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace GraceArranque
{
    // Lo que se sabe del arranque en cada instante. Pintar() solo mira esto: así se puede fotografiar sin abrir nada.
    class Estado
    {
        public double T;                 // segundos desde que se abrió el arrancador
        public int Paso;                 // 0 arrancando · 1 programa abierto · 2 conectada · 3 horarios · 4 velas · 5 lista
        public double[] TPaso = new double[6];   // cuándo se llegó a cada paso (para el parpadeo de la letra)
        public int Velas, VelasTotal = 26;
        public double TLista = -1;       // cuándo se dio por lista (o se saltó)
        public bool Saltada;             // se abre sin estar lista (Esc, «SALTAR» o el programa tardó de más)
        public double TCompuerta = -1;   // cuándo empezó a abrirse la compuerta
        public string Aviso;             // texto rojo abajo (el programa se cerró, no está el archivo…)
        public bool SobreSaltar;         // el ratón está encima de «SALTAR»
    }

    static class Nat
    {
        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int como);
        [DllImport("user32.dll")] public static extern bool AllowSetForegroundWindow(int pid);
        [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, uint cual);
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int cual);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr tras, int x, int y, int cx, int cy, uint f);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
        public delegate bool EnumProc(IntPtr h, IntPtr l);
        [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
        [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
        // Para lanzar el programa sin que Windows ponga el cursor de «ocupado» encima de la animación.
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct STARTUPINFO
        {
            public int cb; public string lpReserved, lpDesktop, lpTitle;
            public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
            public short wShowWindow, cbReserved2;
            public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
        }
        [StructLayout(LayoutKind.Sequential)] public struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        public static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool hereda, uint flags, IntPtr env, string dir, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
        [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll")] public static extern uint WaitForSingleObject(IntPtr h, uint ms);
        public const int SIN_CURSOR_OCUPADO = 0x00000080;          // STARTF_FORCEOFFFEEDBACK
        public static readonly IntPtr ARRIBA = new IntPtr(-1), NO_ARRIBA = new IntPtr(-2), FONDO = new IntPtr(1);
        public const uint SIN_MOVER = 0x0001 | 0x0002 | 0x0010;   // NOSIZE | NOMOVE | NOACTIVATE
        const uint ANTERIOR = 3;                                   // GW_HWNDPREV: la que está justo encima
        static bool SiempreArriba(IntPtr h) { return (GetWindowLong(h, -20) & 0x00000008) != 0; }   // WS_EX_TOPMOST

        // ¿«yo» está por encima de «otra»?
        public static bool Tapa(IntPtr yo, IntPtr otra)
        {
            int n = 0;
            for (IntPtr h = GetWindow(otra, ANTERIOR); h != IntPtr.Zero && n < 2000; h = GetWindow(h, ANTERIOR), n++) if (h == yo) return true;
            return false;
        }

        // 22-dic-2026: deja la animación justo delante del programa (o, si aún no hay ventana, justo detrás de lo
        // que el usuario tiene delante). Antes se iba al fondo del todo y con la tecla Windows se veía el programa cargando.
        public static void DejarDelante(IntPtr yo, IntPtr programa, IntPtr activa)
        {
            SetWindowPos(yo, NO_ARRIBA, 0, 0, 0, 0, SIN_MOVER);
            IntPtr tras = programa != IntPtr.Zero ? GetWindow(programa, ANTERIOR) : activa;
            if (tras == yo) return;
            if (tras == IntPtr.Zero || SiempreArriba(tras))   // encima solo hay ventanas fijas (el menú Inicio, la barra)
            {
                if (programa != IntPtr.Zero && !Tapa(yo, programa)) { SetWindowPos(yo, ARRIBA, 0, 0, 0, 0, SIN_MOVER); SetWindowPos(yo, NO_ARRIBA, 0, 0, 0, 0, SIN_MOVER); }
                return;
            }
            SetWindowPos(yo, tras, 0, 0, 0, 0, SIN_MOVER);
        }
    }

    // 23-dic-2026: qué bróker es este (marca.txt: título de la ventana del programa, nombre, color) y su dibujo en neón
    static class Marca
    {
        public const int CUADROS = 24, LADO = 300;
        public static string Titulo = "GRACEDING", Nombre = ""; public static Color Tono = Color.White;
        public static readonly Bitmap[] Cuadro = new Bitmap[CUADROS];
        static Marca()
        {
            Assembly yo = Assembly.GetExecutingAssembly();
            using (StreamReader r = new StreamReader(yo.GetManifestResourceStream("marca.txt"), Encoding.UTF8))
            {
                Titulo = r.ReadLine().Trim(); Nombre = r.ReadLine().Trim(); string[] q = r.ReadLine().Trim().Split(' ');
                Tono = Color.FromArgb(int.Parse(q[0]), int.Parse(q[1]), int.Parse(q[2]));
            }
            for (int i = 0; i < CUADROS; i++)
                using (Stream s = yo.GetManifestResourceStream("m_" + i.ToString("00") + ".png")) using (Image im = Image.FromStream(s))
                {
                    Cuadro[i] = new Bitmap(LADO, LADO, PixelFormat.Format32bppPArgb);
                    using (Graphics g = Graphics.FromImage(Cuadro[i])) g.DrawImage(im, 0, 0, LADO, LADO);
                }
        }
        public static Bitmap De(double t) { return Cuadro[(int)(t * 12) % CUADROS]; }
    }

    class Ventana : Form
    {
        public const int W = 1600, H = 900;                 // el lienzo en que está dibujado todo
        public const string PROGRAMA = "GRACEDING_programa";
        const double T_ARCO = 2.0, T_CHISPA = 3.0, T_NEGRO = 3.3, T_FONDO = 4.2;   // fases de la entrada
        const double ESPERA_LISTA = 1.8, DURA_COMPUERTA = 0.95;      // «GRACE LISTA» se queda 1,8 s antes de abrir (era 0,9: no daba tiempo a leerlo)
        double TOPE_SIN_LISTA = 100, TOPE_SIN_REGISTRO = 20, TOPE_SIN_VENTANA = 300;     // nunca estorbar: pasado esto, se abre igual
        double TOPE_SIN_PLATAFORMA = 12;      // el motor ya está y la plataforma no se ve (sin internet, pide iniciar sesión…): se abre igual

        static readonly Color NEO = Color.FromArgb(25, 182, 255), NEO2 = Color.FromArgb(143, 230, 255),
            VERDE = Color.FromArgb(25, 245, 138), TENUE = Color.FromArgb(115, 144, 170), TEXTO = Color.FromArgb(226, 244, 255),
            ROJO = Color.FromArgb(255, 77, 94);
        // Cada renglón de la lista cambia de texto según esté por hacer, en marcha o hecho (17-dic-2026: decía
        // «Conectada al bróker» antes de conectar y «Arrancando el programa» seguía igual ya con su visto bueno).
        static readonly string[] POR_HACER = { "Arrancar el programa", "Conectar con el bróker", "Leer los horarios", "Cargar las velas", "Últimos ajustes" };
        static readonly string[] EN_MARCHA = { "Arrancando el programa", "Conectando con el bróker", "Leyendo los horarios", "Cargando velas", "Últimos ajustes" };
        static readonly string[] HECHO = { "Programa arrancado", "Conectada al bróker", "Horarios de 1 minuto", "Velas cargadas", "GRACE lista" };
        static readonly string[] ROTULO = { "ARRANCANDO EL PROGRAMA", "CONECTANDO CON EL BRÓKER", "LEYENDO LOS HORARIOS DE 1 MINUTO", "CARGANDO VELAS", "ÚLTIMOS AJUSTES", "CONECTADA Y CON VELAS" };

        // piezas
        Bitmap fondo, logo, letrasOff, resplandor;
        Bitmap[] letra = new Bitmap[5];
        Point pLogo, pOff; Point[] pLetra = new Point[5];
        Font fLista, fRotulo, fLema, fLista2, fListaOk;
        readonly PointF[] estrellas; readonly float[] faseEstrella;
        readonly Random azar = new Random(7);

        // marcha real
        public Estado E = new Estado();
        readonly Stopwatch reloj = Stopwatch.StartNew();
        readonly System.Windows.Forms.Timer tic = new System.Windows.Forms.Timer();
        readonly string carpeta, rutaRegistro, bitacora;
        readonly bool prueba;          // modo de prueba: fuera de la pantalla, sin robar el teclado, con bitácora
        IntPtr hProc = IntPtr.Zero; int pidProc; DateTime lanzado;     // el programa lanzado (IntPtr.Zero: no se lanzó)
        long posRegistro; string resto = "";
        IntPtr hPrograma = IntPtr.Zero; double tVentana = -1; bool encima; double tUltMirada = -1, tAtencion = -1;
        Bitmap cuadroFinal; bool cerrando; uint miPid; IntPtr fgAnt = new IntPtr(-7); bool mioAnt;
        bool motorListo, plataforma; double tMotorListo = -1;      // «lista» = motor con sus velas + plataforma a la vista
        Bitmap fondoEscala; bool conFondoEscala;                   // el fondo ya llevado al tamaño de la ventana (pantalla completa)
        Dictionary<Bitmap, Bitmap> aEscala = new Dictionary<Bitmap, Bitmap>();     // …y las demás piezas (logo, letras, resplandor)
        float kx = 1, ky = 1;                                      // cuánto se estira el lienzo para llenar la ventana
        Bitmap haloLista;                                          // el resplandor verde de «GRACE LISTA» ya asentado
        double msPintura; int nPintura;                            // solo para la bitácora de la prueba
        Rectangle zonaSaltar = new Rectangle(W - 190, H - 44, 170, 30);

        public Ventana(string carpeta, bool prueba, string bitacora)
        {
            this.carpeta = carpeta; this.prueba = prueba; this.bitacora = bitacora;
            rutaRegistro = Path.Combine(carpeta, "bot.log");
            Text = "GRACE";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            BackColor = Color.Black;
            DoubleBuffered = true;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Opaque, true);
            KeyPreview = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            // 18-dic-2026 (el usuario: «que abra en pantalla completa. Si yo la quiero pequeña la minimizo»): la ventana
            // de Grace abre ocupando toda la pantalla y el arrancador ocupa el mismo sitio desde el principio.
            Rectangle z = Screen.PrimaryScreen.WorkingArea;
            if (z == Screen.PrimaryScreen.Bounds) z.Height -= 1;  // barra de tareas que se esconde sola: 1 px para que pueda asomar
            Bounds = z;
            if (prueba) { Location = new Point(-6000, 80); ShowInTaskbar = false; }
            CargarPiezas();
            if (z.Width != W || z.Height != H) PrepararFondo(z.Width, z.Height);      // antes del primer cuadro, para que no se note
            estrellas = new PointF[46]; faseEstrella = new float[46];
            for (int i = 0; i < estrellas.Length; i++) { estrellas[i] = new PointF((float)(azar.NextDouble() * W), (float)(azar.NextDouble() * H)); faseEstrella[i] = (float)(azar.NextDouble() * 6.28); }
            tic.Interval = 40; tic.Tick += delegate { Latido(); };
            miPid = (uint)Process.GetCurrentProcess().Id;
            string tp = Environment.GetEnvironmentVariable("GRACE_ARRANQUE_TOPES");      // solo para la prueba
            if (prueba && !string.IsNullOrEmpty(tp))
            {
                string[] q = tp.Split(',');
                if (q.Length >= 3) { TOPE_SIN_LISTA = double.Parse(q[0]); TOPE_SIN_REGISTRO = double.Parse(q[1]); TOPE_SIN_VENTANA = double.Parse(q[2]); }
                if (q.Length >= 4) TOPE_SIN_PLATAFORMA = double.Parse(q[3]);
            }
        }

        protected override bool ShowWithoutActivation { get { return prueba; } }
        protected override CreateParams CreateParams
        {
            get { CreateParams c = base.CreateParams; if (prueba) c.ExStyle |= 0x08000000 | 0x00000080; return c; }   // NOACTIVATE | TOOLWINDOW
        }

        // ───────────────────────── piezas ─────────────────────────
        static Bitmap Pieza(string nombre)
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(nombre))
            using (Image im = Image.FromStream(s))
            {
                Bitmap b = new Bitmap(im.Width, im.Height, PixelFormat.Format32bppPArgb);
                using (Graphics g = Graphics.FromImage(b)) { g.DrawImage(im, 0, 0, im.Width, im.Height); }
                return b;
            }
        }

        void CargarPiezas()
        {
            fondo = Pieza("fondo.jpg"); logo = Pieza("logo.png"); letrasOff = Pieza("letras_off.png");
            for (int i = 0; i < 5; i++) letra[i] = Pieza("letra_" + i + ".png");
            using (StreamReader r = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("piezas.txt")))
            {
                string l;
                while ((l = r.ReadLine()) != null)
                {
                    string[] p = l.Trim().Split(' ');
                    if (p.Length < 3) continue;
                    Point pt = new Point(int.Parse(p[1]), int.Parse(p[2]));
                    if (p[0] == "logo") pLogo = pt;
                    else if (p[0] == "letras_off") pOff = pt;
                    else if (p[0].StartsWith("letra_")) pLetra[int.Parse(p[0].Substring(6))] = pt;
                }
            }
            fLista = Letra(new[] { "Cascadia Code", "Consolas" }, 17f, FontStyle.Regular);
            fLista2 = Letra(new[] { "Cascadia Code", "Consolas" }, 13f, FontStyle.Regular);
            fRotulo = Letra(new[] { "Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI" }, 17f, FontStyle.Regular);
            fLema = Letra(new[] { "Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI" }, 15f, FontStyle.Regular);
            fListaOk = Letra(new[] { "Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI" }, 40f, FontStyle.Bold);
            // resplandor del chispazo, hecho una sola vez (a media medida y estirado: es un degradado, no se nota)
            using (Bitmap chico = new Bitmap(560, 560, PixelFormat.Format32bppPArgb))
            {
                using (Graphics g = Graphics.FromImage(chico))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    Halo(g, 280, 280, 280, NEO, 0.65);
                    Halo(g, 280, 280, 150, Color.FromArgb(190, 240, 255), 0.72);
                }
                resplandor = new Bitmap(1120, 1120, PixelFormat.Format32bppPArgb);
                using (Graphics g = Graphics.FromImage(resplandor))
                {
                    g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                    g.DrawImage(chico, new Rectangle(0, 0, 1120, 1120), 0, 0, 560, 560, GraphicsUnit.Pixel);
                }
            }
        }

        static Font Letra(string[] nombres, float px, FontStyle st)
        {
            foreach (string n in nombres)
            {
                try { using (FontFamily f = new FontFamily(n)) { return new Font(f, px, st, GraphicsUnit.Pixel); } } catch { }
            }
            return new Font(FontFamily.GenericSansSerif, px, st, GraphicsUnit.Pixel);
        }

        // ───────────────────────── dibujo ─────────────────────────
        static double Suave(double x) { x = Math.Max(0, Math.Min(1, x)); return x * x * (3 - 2 * x); }
        static Color A(Color c, double a) { return Color.FromArgb((int)Math.Max(0, Math.Min(255, a * 255)), c); }

        void Imagen(Graphics g, Bitmap b, int x, int y, double alfa) { Imagen(g, b, x, y, alfa, false); }

        void Imagen(Graphics g, Bitmap b, int x, int y, double alfa, bool azulada)
        {
            if (alfa <= 0.004) return;
            // A pantalla completa (18-dic-2026) la pieza ya está llevada a ese tamaño y se pone tal cual: estirarla
            // en cada cuadro triplicaba lo que tarda en pintarse y la animación iba a tirones.
            GraphicsState gs = null; Bitmap be;
            if (conFondoEscala && aEscala.TryGetValue(b, out be))
            {
                gs = g.Save(); g.ResetTransform();
                x = (int)Math.Round(x * kx); y = (int)Math.Round(y * ky); b = be;
            }
            if (alfa >= 0.996) g.DrawImage(b, x, y, b.Width, b.Height);
            else using (ImageAttributes ia = new ImageAttributes())
            {
                ColorMatrix m = new ColorMatrix(); m.Matrix33 = (float)alfa;
                if (azulada) { m.Matrix00 = 0.45f; m.Matrix11 = 0.80f; }      // un blanco a medias sobre azul se ve marrón: va azulado
                ia.SetColorMatrix(m);
                g.DrawImage(b, new Rectangle(x, y, b.Width, b.Height), 0, 0, b.Width, b.Height, GraphicsUnit.Pixel, ia);
            }
            if (gs != null) g.Restore(gs);
        }

        static void Halo(Graphics g, float cx, float cy, float r, Color centro, double alfa)
        {
            if (alfa <= 0.004 || r < 1) return;
            using (GraphicsPath p = new GraphicsPath())
            {
                p.AddEllipse(cx - r, cy - r, 2 * r, 2 * r);
                using (PathGradientBrush b = new PathGradientBrush(p))
                {
                    b.CenterPoint = new PointF(cx, cy);
                    b.CenterColor = A(centro, alfa);
                    b.SurroundColors = new[] { Color.FromArgb(0, centro) };
                    b.FocusScales = new PointF(0.08f, 0.08f);
                    g.FillEllipse(b, cx - r, cy - r, 2 * r, 2 * r);
                }
            }
        }

        static void Texto(Graphics g, string s, Font f, Color c, float x, float y, float espacio, bool derecha)
        {
            // texto con las letras separadas (GDI+ no trae «letter-spacing»)
            using (StringFormat sf = (StringFormat)StringFormat.GenericTypographic.Clone())
            using (SolidBrush b = new SolidBrush(c))
            {
                sf.FormatFlags |= StringFormatFlags.MeasureTrailingSpaces;
                float ancho = 0; float[] w = new float[s.Length];
                for (int i = 0; i < s.Length; i++) { w[i] = g.MeasureString(s[i].ToString(), f, 1000, sf).Width; ancho += w[i] + espacio; }
                ancho -= espacio;
                float px = derecha ? x - ancho : x;
                for (int i = 0; i < s.Length; i++) { g.DrawString(s[i].ToString(), f, b, px, y, sf); px += w[i] + espacio; }
            }
        }

        static float AnchoTexto(Graphics g, string s, Font f, float espacio)
        {
            using (StringFormat sf = (StringFormat)StringFormat.GenericTypographic.Clone())
            {
                sf.FormatFlags |= StringFormatFlags.MeasureTrailingSpaces;
                float ancho = 0;
                for (int i = 0; i < s.Length; i++) ancho += g.MeasureString(s[i].ToString(), f, 1000, sf).Width + espacio;
                return ancho - espacio;
            }
        }

        public static double Porcentaje(Estado e)
        {
            // Repartido según lo que dura cada etapa desde la noche del 17-dic-2026 (los históricos ya no se leen
            // enteros al abrir): arrancar ~6 s, conectar ~4 s, horarios y velas ~6 s (llegan juntos). Dentro de
            // cada etapa avanza por tiempo sin llegar nunca al tramo de la siguiente; las velas, por las que van
            // cargadas (se cuentan también si llegan antes que los horarios).
            double velas = e.Velas / (double)Math.Max(1, e.VelasTotal);
            switch (e.Paso)
            {
                case 0: return 30 * (1 - Math.Exp(-e.T / 5.0));
                case 1: return 32 + 20 * (1 - Math.Exp(-(e.T - e.TPaso[1]) / 3.0));
                case 2: return 54 + 40 * Math.Max(velas, 0.15 * (1 - Math.Exp(-(e.T - e.TPaso[2]) / 3.0)));
                case 3: return 54 + 40 * Math.Max(velas, 0.15);
                case 4: return 97;
                default: return 100;
            }
        }

        // Brillo de cada letra del letrero: apagada, a medias (latiendo) mientras su paso está en marcha, y encendida
        // con un parpadeo de tubo de neón al terminar su paso.
        double BrilloLetra(Estado e, int i, int semilla)
        {
            if (e.Paso > i)
            {
                double dt = e.T - e.TPaso[i + 1];
                if (dt < 0.55)
                {
                    int q = (int)(dt / 0.055);
                    int r = (q * 7919 + i * 131 + 17) % 10;
                    return (r < 4) ? 0.25 : 1.0;
                }
                return 1.0;
            }
            if (e.Paso == i) return 0.20 + 0.16 * (0.5 + 0.5 * Math.Sin(e.T * 3.2));
            return 0;
        }

        public void Pintar(Graphics g, Estado e)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.InterpolationMode = InterpolationMode.Bilinear;
            g.PixelOffsetMode = PixelOffsetMode.HighSpeed;
            double t = e.T;
            // La entrada va por partes: la G y el chispazo sobre negro, se apagan, y entra el fondo con el letrero.
            double f3 = Suave((t - T_NEGRO) / (T_FONDO - T_NEGRO));          // 0→1: entra el fondo con el letrero
            bool entrada = t < T_NEGRO;

            if (entrada) g.Clear(Color.Black);
            else
            {
                g.CompositingMode = CompositingMode.SourceCopy;
                if (conFondoEscala && fondoEscala != null)
                {
                    GraphicsState st = g.Save(); g.ResetTransform();
                    g.DrawImageUnscaled(fondoEscala, 0, 0);
                    g.Restore(st);
                }
                else g.DrawImage(fondo, 0, 0, W, H);
                g.CompositingMode = CompositingMode.SourceOver;
                double respira = 0.05 + 0.05 * Math.Sin(t * 0.9);
                using (SolidBrush b = new SolidBrush(A(Color.Black, (1 - f3) + f3 * respira))) g.FillRectangle(b, 0, 0, W, H);
            }

            // ── 1 y 2: la G se dibuja, chispazo ──
            if (entrada)
            {
                float cx = pLogo.X + logo.Width / 2f + 1, cy = pLogo.Y + logo.Height / 2f + 1, R = 200f;
                if (t < T_ARCO)
                {
                    double p = Suave(t / (T_ARCO - 0.15));
                    float barrido = (float)(-346 * p);
                    GraphicsState gs = g.Save();
                    using (GraphicsPath sector = new GraphicsPath())
                    {
                        sector.AddPie(cx - 320, cy - 320, 640, 640, -2f, barrido == 0 ? -0.01f : barrido);
                        using (Region rg = new Region(sector))
                        using (GraphicsPath dentro = new GraphicsPath())
                        {
                            dentro.AddEllipse(cx - R * 0.70f, cy - R * 0.70f, R * 1.40f, R * 1.40f);
                            rg.Exclude(dentro);
                            g.SetClip(rg, CombineMode.Replace);
                            Imagen(g, logo, pLogo.X, pLogo.Y, 1);
                        }
                    }
                    g.Restore(gs);
                    if (p < 0.995)
                    {
                        double ang = (-2 + barrido) * Math.PI / 180.0;
                        float sx = cx + (float)Math.Cos(ang) * R * 0.875f, sy = cy + (float)Math.Sin(ang) * R * 0.875f;
                        using (LinearGradientBrush lb = new LinearGradientBrush(new PointF(sx - 150, sy), new PointF(sx + 150, sy), Color.Transparent, Color.Transparent))
                        {
                            ColorBlend cb = new ColorBlend(3);
                            cb.Colors = new[] { Color.FromArgb(0, NEO2), Color.FromArgb(235, 255, 255, 255), Color.FromArgb(0, NEO2) };
                            cb.Positions = new[] { 0f, 0.5f, 1f };
                            lb.InterpolationColors = cb;
                            g.FillRectangle(lb, sx - 149, sy - 1.2f, 298, 2.4f);
                        }
                        Halo(g, sx, sy, 64, NEO, 0.85);
                        Halo(g, sx, sy, 26, Color.White, 1.0);
                    }
                }
                else
                {
                    double d = t - T_ARCO;                       // chispazo
                    double golpe = Math.Max(0, 1 - d / 0.45);
                    // el resplandor va ya dibujado a todo dar (es lento de hacer en cada cuadro); se baja con un velo negro
                    Imagen(g, resplandor, (int)cx - resplandor.Width / 2, (int)cy - resplandor.Height / 2, 1);
                    using (SolidBrush b = new SolidBrush(A(Color.Black, 0.52 * (1 - golpe)))) g.FillRectangle(b, (int)cx - resplandor.Width / 2, (int)cy - resplandor.Height / 2, resplandor.Width, resplandor.Height);
                    Imagen(g, logo, pLogo.X, pLogo.Y, 1);
                    if (d < 1.05)
                    {
                        // interferencia: dos tiras del logo corridas de lado y dos cortes de luz
                        int q = (int)(d / 0.07);
                        int r1 = (q * 9301 + 49297) % 233280, r2 = (q * 4096 + 150889) % 714025;
                        int y1 = pLogo.Y + 60 + r1 % 250, h1 = 26 + r1 % 60, dx1 = -14 - r1 % 26;
                        int y2 = pLogo.Y + 90 + r2 % 260, h2 = 20 + r2 % 50, dx2 = 12 + r2 % 28;
                        double fz = Math.Max(0, 1 - d / 1.05);
                        Tira(g, y1, h1, dx1, 0.75 * fz, true);
                        Tira(g, y2, h2, dx2, 0.75 * fz, false);
                        using (Pen pn = new Pen(A(Color.FromArgb(200, 242, 255), 0.85 * fz), 2f))
                        {
                            g.DrawLine(pn, 0, y1 + h1 / 2, W, y1 + h1 / 2);
                            pn.Color = A(Color.FromArgb(200, 242, 255), 0.45 * fz);
                            g.DrawLine(pn, 0, y2 + h2, W, y2 + h2);
                        }
                    }
                    if (d < 0.22) using (SolidBrush b = new SolidBrush(A(Color.FromArgb(214, 244, 255), 0.55 * (1 - d / 0.22)))) g.FillRectangle(b, 0, 0, W, H);
                    // se apaga antes de que entre el fondo
                    double apaga = Suave((t - T_CHISPA) / (T_NEGRO - T_CHISPA));
                    if (apaga > 0) using (SolidBrush b = new SolidBrush(A(Color.Black, apaga))) g.FillRectangle(b, 0, 0, W, H);
                }
            }

            // estrellas
            for (int i = 0; i < estrellas.Length; i++)
            {
                double a = (0.25 + 0.55 * (0.5 + 0.5 * Math.Sin(t * 1.7 + faseEstrella[i]))) * (1 - 0.6 * f3);
                float r = (i % 5 == 0) ? 2.2f : 1.4f;
                using (SolidBrush b = new SolidBrush(A(i % 3 == 0 ? NEO : NEO2, a))) g.FillEllipse(b, estrellas[i].X, estrellas[i].Y, r, r);
            }

            // ── 3: letrero, lista, barra ──
            if (f3 > 0)
            {
                Imagen(g, letrasOff, pOff.X, pOff.Y, f3);
                for (int i = 0; i < 5; i++) { double br = BrilloLetra(e, i, 0); Imagen(g, letra[i], pLetra[i].X, pLetra[i].Y, f3 * (br < 0.9 ? br * 1.5 : br), br < 0.9); }

                // línea de luz que baja despacio
                double ciclo = (t % 5.5) / 5.5; float ys = (float)(ciclo * (H + 120)) - 60;
                using (LinearGradientBrush lb = new LinearGradientBrush(new PointF(0, ys - 60), new PointF(0, ys + 1), Color.FromArgb(0, NEO), A(NEO2, 0.10 * f3)))
                    g.FillRectangle(lb, 0, ys - 59, W, 59);
                using (Pen pn = new Pen(A(NEO2, 0.22 * f3), 1f)) g.DrawLine(pn, 0, ys, W, ys);

                // lista
                float lx = 64, ly = 196;
                for (int i = 0; i < 5; i++)
                {
                    bool hecho = e.Paso > i, enMarcha = e.Paso == i;
                    float cy = ly + i * 40;
                    RectangleF c = new RectangleF(lx, cy, 24, 24);
                    if (hecho)
                    {
                        Halo(g, lx + 12, cy + 12, 26, VERDE, 0.45 * f3);
                        using (SolidBrush b = new SolidBrush(A(VERDE, f3))) g.FillEllipse(b, c);
                        using (Pen pn = new Pen(A(Color.FromArgb(0, 25, 13), f3), 2.6f))
                        { pn.StartCap = LineCap.Round; pn.EndCap = LineCap.Round; pn.LineJoin = LineJoin.Round; g.DrawLines(pn, new[] { new PointF(lx + 6.5f, cy + 12.5f), new PointF(lx + 10.5f, cy + 16.5f), new PointF(lx + 17.5f, cy + 8f) }); }
                    }
                    else if (enMarcha)
                    {
                        Halo(g, lx + 12, cy + 12, 24, NEO, 0.40 * f3);
                        using (Pen pn = new Pen(A(NEO, 0.35 * f3), 2f)) g.DrawEllipse(pn, c);
                        using (Pen pn = new Pen(A(NEO2, f3), 2.4f)) { pn.StartCap = LineCap.Round; pn.EndCap = LineCap.Round; g.DrawArc(pn, c, (float)((t * 300) % 360), 100); }
                    }
                    else using (Pen pn = new Pen(A(NEO2, 0.30 * f3), 1.6f)) g.DrawEllipse(pn, c);
                    string tx = hecho ? HECHO[i] : (enMarcha ? EN_MARCHA[i] : POR_HACER[i]);
                    if (i == 3 && enMarcha && e.Velas > 0) tx = "Cargando velas  " + Math.Min(e.Velas, e.VelasTotal) + " / " + e.VelasTotal;
                    if (i == 3 && hecho) tx = "Velas cargadas  " + e.VelasTotal + " / " + e.VelasTotal;
                    Color col = hecho ? TEXTO : (enMarcha ? NEO2 : TENUE);
                    Texto(g, tx, fLista, A(col, f3), lx + 38, cy + 2, 1.6f, false);
                }

                // el dibujo del bróker, a la derecha de la lista
                Imagen(g, Marca.De(t), W - 64 - 270, 142, f3);
                float mw = AnchoTexto(g, Marca.Nombre, fRotulo, 6f);
                Texto(g, Marca.Nombre, fRotulo, A(Color.FromArgb((Marca.Tono.R + 255) / 2, (Marca.Tono.G + 255) / 2, (Marca.Tono.B + 255) / 2), f3), W - 64 - 120 - mw / 2, 430, 6f, false);

                // barra
                double pct = Porcentaje(e);
                bool lista = e.Paso >= 5;
                int segs = 22; float bx = 312, bw = W - 2 * 312, by = H - 126, gap = 9, sw = (bw - gap * (segs - 1)) / segs, sh = 24;
                int llenos = (int)Math.Floor(pct / 100.0 * segs + 0.0001);
                for (int i = 0; i < segs; i++)
                {
                    float x0 = bx + i * (sw + gap);
                    PointF[] p = { new PointF(x0 + 10, by), new PointF(x0 + sw + 10, by), new PointF(x0 + sw, by + sh), new PointF(x0, by + sh) };
                    bool on = i < llenos;
                    Color cc = lista ? VERDE : NEO;
                    if (on)
                    {
                        Halo(g, x0 + sw / 2 + 5, by + sh / 2, sw * 0.95f, cc, 0.30 * f3);
                        using (SolidBrush b = new SolidBrush(A(cc, f3))) g.FillPolygon(b, p);
                        using (Pen pn = new Pen(A(lista ? Color.FromArgb(184, 255, 224) : Color.FromArgb(185, 241, 255), f3), 1.4f)) g.DrawPolygon(pn, p);
                    }
                    else
                    {
                        double late = (i == llenos && !lista) ? 0.10 + 0.22 * (0.5 + 0.5 * Math.Sin(t * 5)) : 0.07;
                        using (SolidBrush b = new SolidBrush(A(NEO2, late * f3))) g.FillPolygon(b, p);
                        using (Pen pn = new Pen(A(NEO2, 0.32 * f3), 1.2f)) g.DrawPolygon(pn, p);
                    }
                }
                string rot = ROTULO[Math.Min(5, e.Paso)];
                if (e.Paso == 3 && e.Velas > 0) rot = "CARGANDO VELAS  " + Math.Min(e.Velas, e.VelasTotal) + " / " + e.VelasTotal;
                if (e.Saltada && !lista) rot = "ABRIENDO";
                Texto(g, rot, fRotulo, A(lista ? VERDE : NEO2, f3), bx + 4, by + sh + 14, 4.2f, false);
                Texto(g, ((int)Math.Round(pct)) + " %", fRotulo, A(Color.White, f3), bx + bw + 6, by + sh + 14, 4.2f, true);

                // lema o aviso
                if (e.Aviso != null)
                {
                    float aw = AnchoTexto(g, e.Aviso, fLema, 4f);
                    Texto(g, e.Aviso, fLema, A(ROJO, f3), (W - aw) / 2, H - 46, 4f, false);
                }
                else if (lista)
                {
                    // 17-dic-2026: grande y con su entrada (iba en letra de 17 y duraba menos de un segundo)
                    double dl = e.TLista >= 0 ? t - e.TLista : 9;            // segundos desde que quedó lista
                    double entra = Suave(dl / 0.30), golpe = 1 - Suave(dl / 0.65);
                    string ok = "GRACE  LISTA"; float esp = 13f, aw = AnchoTexto(g, ok, fListaOk, esp);
                    float x0 = (W - aw) / 2 + 27, y0 = H - 73, cy = y0 + 24;
                    if (dl >= 0.66) HaloListaFijo(g, W / 2f, cy);         // ya asentado: de una imagen hecha una vez
                    else Halo(g, W / 2f, cy, 420, VERDE, (0.20 + 0.25 * golpe) * entra);
                    Color col = Color.FromArgb(255, (int)(VERDE.R + (255 - VERDE.R) * golpe), (int)(VERDE.G + (255 - VERDE.G) * golpe), (int)(VERDE.B + (255 - VERDE.B) * golpe));
                    using (Pen pn = new Pen(A(col, entra), 5.2f)) { pn.StartCap = LineCap.Round; pn.EndCap = LineCap.Round; pn.LineJoin = LineJoin.Round; g.DrawLines(pn, new[] { new PointF(x0 - 62, cy + 1), new PointF(x0 - 50, cy + 14), new PointF(x0 - 27, cy - 14) }); }
                    Texto(g, ok, fListaOk, A(col, entra), x0, y0, esp, false);
                }
                else
                {
                    string lema = "AQUÍ SE VIENE A COBRAR"; float aw = AnchoTexto(g, lema, fLema, 12f);
                    Texto(g, lema, fLema, A(TENUE, f3), (W - aw) / 2, H - 46, 12f, false);
                }

                // saltar
                if (!lista && e.TCompuerta < 0)
                    Texto(g, "ESC · SALTAR  ›", fLista2, A(e.SobreSaltar ? Color.White : TENUE, (e.SobreSaltar ? 1.0 : 0.75) * f3), W - 34, H - 38, 2.4f, true);
            }

            // borde de neón
            using (Pen pn = new Pen(Color.FromArgb(150, 13, 92, 138), 1f)) g.DrawRectangle(pn, 0, 0, W - 1, H - 1);
        }

        // El resplandor grande de «GRACE LISTA» es lo más caro de pintar de esa fase (un degradado de 840 px de
        // ancho en cada cuadro). Pasada su entrada ya no cambia: se hace una vez, al tamaño de la ventana, y se pone tal cual.
        void HaloListaFijo(Graphics g, float cx, float cy)
        {
            float sx = conFondoEscala ? kx : 1f, sy = conFondoEscala ? ky : 1f;
            int an = (int)Math.Ceiling(840 * sx), al = (int)Math.Ceiling(840 * sy);
            if (haloLista == null || haloLista.Width != an || haloLista.Height != al)
            {
                if (haloLista != null) haloLista.Dispose();
                haloLista = new Bitmap(an, al, PixelFormat.Format32bppPArgb);
                using (Graphics gh = Graphics.FromImage(haloLista))
                {
                    gh.SmoothingMode = SmoothingMode.AntiAlias;
                    gh.ScaleTransform(sx, sy);
                    Halo(gh, 420, 420, 420, VERDE, 0.20);
                }
            }
            GraphicsState gs = g.Save(); g.ResetTransform();
            g.DrawImage(haloLista, (int)Math.Round((cx - 420) * sx), (int)Math.Round((cy - 420) * sy), an, al);
            g.Restore(gs);
        }

        void Tira(Graphics g, int y, int h, int dx, double alfa, bool fria)
        {
            if (alfa <= 0.01) return;
            int sy = y - pLogo.Y; if (sy < 0) { h += sy; sy = 0; }
            if (sy + h > logo.Height) h = logo.Height - sy;
            if (h <= 0) return;
            using (ImageAttributes ia = new ImageAttributes())
            {
                ColorMatrix m = fria
                    ? new ColorMatrix(new[] { new float[] { 0.2f, 0, 0, 0, 0 }, new float[] { 0.9f, 1.3f, 0.3f, 0, 0 }, new float[] { 0, 0.2f, 0.9f, 0, 0 }, new float[] { 0, 0, 0, (float)alfa, 0 }, new float[] { 0, 0, 0, 0, 1 } })
                    : new ColorMatrix(new[] { new float[] { 1.2f, 0.2f, 0.9f, 0, 0 }, new float[] { 0.6f, 0.3f, 0.6f, 0, 0 }, new float[] { 0.5f, 0.1f, 0.9f, 0, 0 }, new float[] { 0, 0, 0, (float)alfa, 0 }, new float[] { 0, 0, 0, 0, 1 } });
                ia.SetColorMatrix(m);
                Bitmap b = logo, be; GraphicsState gs = null;
                int x = pLogo.X + dx, yy = pLogo.Y + sy;
                if (conFondoEscala && aEscala.TryGetValue(logo, out be))
                {
                    gs = g.Save(); g.ResetTransform();
                    x = (int)Math.Round(x * kx); yy = (int)Math.Round(yy * ky);
                    sy = (int)Math.Round(sy * ky); h = Math.Max(1, (int)Math.Round(h * ky));
                    if (sy + h > be.Height) h = be.Height - sy;
                    b = be;
                }
                if (h > 0) g.DrawImage(b, new Rectangle(x, yy, b.Width, h), 0, sy, b.Width, h, GraphicsUnit.Pixel, ia);
                if (gs != null) g.Restore(gs);
            }
        }

        // Compuerta: el último cuadro partido en dos mitades que se van una hacia arriba y otra hacia abajo.
        public void PintarCompuerta(Graphics g, Bitmap cuadro, double p, int an, int al)
        {
            int d = (int)Math.Round(Suave(p) * (al / 2.0 + 4));
            int m = al / 2;
            g.CompositingMode = CompositingMode.SourceCopy;
            g.DrawImage(cuadro, new Rectangle(0, -d, an, m), new Rectangle(0, 0, an, m), GraphicsUnit.Pixel);
            g.DrawImage(cuadro, new Rectangle(0, m + d, an, al - m), new Rectangle(0, m, an, al - m), GraphicsUnit.Pixel);
            g.CompositingMode = CompositingMode.SourceOver;
            double luz = Math.Min(1, p * 6) * (1 - 0.5 * p);
            if (m - d > 0)
            {
                using (LinearGradientBrush lb = new LinearGradientBrush(new Point(0, m - d - 46), new Point(0, m - d), Color.FromArgb(0, NEO), A(NEO, 0.85 * luz)))
                    g.FillRectangle(lb, 0, m - d - 45, an, 45);
                using (SolidBrush b = new SolidBrush(A(Color.FromArgb(216, 246, 255), luz))) g.FillRectangle(b, 0, m - d - 2, an, 2);
                using (LinearGradientBrush lb = new LinearGradientBrush(new Point(0, m + d - 1), new Point(0, m + d + 46), A(NEO, 0.85 * luz), Color.FromArgb(0, NEO)))
                    g.FillRectangle(lb, 0, m + d, an, 45);
                using (SolidBrush b = new SolidBrush(A(Color.FromArgb(216, 246, 255), luz))) g.FillRectangle(b, 0, m + d, an, 2);
            }
        }

        protected override void OnPaint(PaintEventArgs ev)
        {
            Graphics g = ev.Graphics;
            int an = ClientSize.Width, al = ClientSize.Height;
            if (E.TCompuerta >= 0 && cuadroFinal != null)
            {
                PintarCompuerta(g, cuadroFinal, (E.T - E.TCompuerta) / DURA_COMPUERTA, an, al);
                return;
            }
            long t0 = Stopwatch.GetTimestamp();
            PintarEscalado(g, an, al, E);
            if (bitacora != null)
            {
                msPintura += (Stopwatch.GetTimestamp() - t0) * 1000.0 / Stopwatch.Frequency;
                if (++nPintura == 50) { Nota(string.Format("pintura: {0:0.0} ms de media en {1}x{2}", msPintura / nPintura, an, al)); msPintura = 0; nPintura = 0; }
            }
        }

        // El fondo y las demás piezas, llevados una sola vez al tamaño de la ventana.
        public void PrepararFondo(int an, int al)
        {
            if (fondoEscala != null && fondoEscala.Width == an && fondoEscala.Height == al) return;
            if (fondoEscala != null) { fondoEscala.Dispose(); fondoEscala = null; }
            foreach (Bitmap v in aEscala.Values) v.Dispose();
            aEscala.Clear();
            if (fondo == null || an < 1 || al < 1) return;
            kx = an / (float)W; ky = al / (float)H;
            fondoEscala = Estirada(fondo, an, al);
            aEscala[logo] = Estirada(logo, 0, 0); aEscala[letrasOff] = Estirada(letrasOff, 0, 0); aEscala[resplandor] = Estirada(resplandor, 0, 0);
            for (int i = 0; i < 5; i++) aEscala[letra[i]] = Estirada(letra[i], 0, 0);
            foreach (Bitmap m in Marca.Cuadro) aEscala[m] = Estirada(m, 0, 0);
        }

        Bitmap Estirada(Bitmap de, int an, int al)
        {
            if (an < 1) an = Math.Max(1, (int)Math.Round(de.Width * kx));
            if (al < 1) al = Math.Max(1, (int)Math.Round(de.Height * ky));
            Bitmap b = new Bitmap(an, al, PixelFormat.Format32bppPArgb);
            using (Graphics g = Graphics.FromImage(b))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                g.PixelOffsetMode = PixelOffsetMode.Half;
                g.CompositingMode = CompositingMode.SourceCopy;
                using (ImageAttributes ia = new ImageAttributes())
                {
                    ia.SetWrapMode(WrapMode.TileFlipXY);          // sin borde oscuro en los cantos al escalar
                    g.DrawImage(de, new Rectangle(0, 0, an, al), 0, 0, de.Width, de.Height, GraphicsUnit.Pixel, ia);
                }
            }
            return b;
        }

        // Pinta el cuadro llenando una ventana de an × al (el lienzo es de 1600 × 900).
        public void PintarEscalado(Graphics g, int an, int al, Estado e)
        {
            if (an == W && al == H) { Pintar(g, e); return; }
            PrepararFondo(an, al);
            GraphicsState gs = g.Save();
            g.ScaleTransform(an / (float)W, al / (float)H); conFondoEscala = true;
            try { Pintar(g, e); } finally { conFondoEscala = false; g.Restore(gs); }
        }

        // Modo de fotos: un cuadro pintado al tamaño de la pantalla, igual que en OnPaint, y lo que cuesta.
        public double CuadroEscalado(int an, int al, Estado e, int veces, string ruta)
        {
            using (Bitmap b = new Bitmap(an, al, PixelFormat.Format32bppPArgb))
            using (Graphics g = Graphics.FromImage(b))
            {
                PrepararFondo(an, al);
                Stopwatch sw = Stopwatch.StartNew();
                for (int i = 0; i < veces; i++) { PintarEscalado(g, an, al, e); if (i < veces - 1) e.T += 0.033; }
                sw.Stop();
                if (ruta != null) b.Save(ruta, ImageFormat.Png);
                return sw.ElapsedMilliseconds / (double)veces;
            }
        }

        // Modo de fotos: lo mismo sobre un búfer como el que usa la ventana de verdad (no se muestra en pantalla).
        public double CuadroEnBufer(int an, int al, Estado e, int veces)
        {
            using (Graphics gp = Graphics.FromHwnd(IntPtr.Zero))
            using (BufferedGraphics bg = BufferedGraphicsManager.Current.Allocate(gp, new Rectangle(0, 0, an, al)))
            {
                PrepararFondo(an, al);
                Stopwatch sw = Stopwatch.StartNew();
                for (int i = 0; i < veces; i++) { PintarEscalado(bg.Graphics, an, al, e); if (i < veces - 1) e.T += 0.033; }
                sw.Stop();
                return sw.ElapsedMilliseconds / (double)veces;
            }
        }

        // ───────────────────────── marcha real ─────────────────────────
        void Nota(string s)
        {
            if (bitacora == null) return;
            try { File.AppendAllText(bitacora, string.Format("{0,7:0.00}  {1}\r\n", reloj.Elapsed.TotalSeconds, s), Encoding.UTF8); } catch { }
        }

        protected override void OnShown(EventArgs ev)
        {
            base.OnShown(ev);
            Nota("arrancador abierto en " + Bounds);
            Lanzar();
            tic.Start();
        }

        void Lanzar()
        {
            string exe = Path.Combine(carpeta, PROGRAMA + ".exe");
            try { posRegistro = File.Exists(rutaRegistro) ? new FileInfo(rutaRegistro).Length : 0; } catch { posRegistro = 0; }
            if (!File.Exists(exe)) { E.Aviso = "NO ENCUENTRO " + PROGRAMA.ToUpper() + ".EXE"; Nota("no está el programa"); E.TPaso[1] = 0; return; }
            try
            {
                // 17-dic-2026: lanzado con Process.Start, Windows ponía el cursor de «ocupado» (flecha con el
                // circulito) varios segundos encima de la animación. Con esta marca no lo pone.
                Nat.STARTUPINFO si = new Nat.STARTUPINFO();
                si.cb = Marshal.SizeOf(typeof(Nat.STARTUPINFO));
                si.dwFlags = Nat.SIN_CURSOR_OCUPADO;
                Nat.PROCESS_INFORMATION pi;
                lanzado = DateTime.Now;
                // carpeta de trabajo = la del programa: de ahí lee su config.ini
                if (!Nat.CreateProcessW(exe, new StringBuilder("\"" + exe + "\""), IntPtr.Zero, IntPtr.Zero, false, 0, IntPtr.Zero, carpeta, ref si, out pi))
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                Nat.CloseHandle(pi.hThread);
                hProc = pi.hProcess; pidProc = pi.dwProcessId;
                Nota("programa lanzado, pid " + pidProc + "; registro desde el byte " + posRegistro);
            }
            catch (Exception ex) { hProc = IntPtr.Zero; E.Aviso = "NO PUDE ABRIR EL PROGRAMA"; Nota("fallo al lanzar: " + ex.Message); }
        }

        void Paso(int n)
        {
            if (n <= E.Paso) return;
            for (int i = E.Paso + 1; i <= n; i++) E.TPaso[i] = E.T;     // si se saltó alguno, se dan por hechos a la vez
            E.Paso = n;
            Nota("paso " + n + (n == 5 ? " (lista)" : ""));
            if (n == 5 && E.TLista < 0) E.TLista = E.T;
        }

        void LeerRegistro()
        {
            try
            {
                if (!File.Exists(rutaRegistro)) return;
                using (FileStream fs = new FileStream(rutaRegistro, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    if (fs.Length < posRegistro) posRegistro = 0;          // lo vaciaron
                    if (fs.Length == posRegistro) return;
                    fs.Seek(posRegistro, SeekOrigin.Begin);
                    byte[] buf = new byte[Math.Min(fs.Length - posRegistro, 1 << 20)];
                    int n = fs.Read(buf, 0, buf.Length);
                    posRegistro += n;
                    resto += Encoding.UTF8.GetString(buf, 0, n);
                }
                int corte;
                while ((corte = resto.IndexOf('\n')) >= 0)
                {
                    string l = resto.Substring(0, corte); resto = resto.Substring(corte + 1);
                    Linea(l);
                }
                if (resto.Length > 20000) resto = "";
            }
            catch { }
        }

        void Linea(string l)
        {
            if (l.Contains("Logger inicializado")) Paso(1);
            else if (l.Contains("Conectado y autenticado")) Paso(2);
            else if (l.Contains("Horarios de 1 minuto")) Paso(3);
            else if (l.Contains("Progreso: "))
            {
                int i = l.IndexOf("Progreso: ") + 10, j = l.IndexOf('/', i);
                int a, b;
                if (j > i && int.TryParse(l.Substring(i, j - i).Trim(), out a))
                {
                    string r = l.Substring(j + 1).Trim(); int k = 0; while (k < r.Length && char.IsDigit(r[k])) k++;
                    if (k > 0 && int.TryParse(r.Substring(0, k), out b) && b > 0) E.VelasTotal = b;
                    if (E.Paso < 3) Paso(3);
                    E.Velas = Math.Max(E.Velas, a);
                }
            }
            else if (l.Contains("rico descargado")) { if (E.Paso < 3) Paso(3); E.Velas = E.VelasTotal; Paso(4); }
            else if (l.Contains("SUSCRIPCI") && l.Contains("COMPLETA")) { E.Velas = E.VelasTotal; MotorListo(); }
            else if (l.Contains("Plataforma a la vista"))
            {
                if (!plataforma) { plataforma = true; Nota("la plataforma ya se ve"); }
                if (motorListo) Paso(5);
            }
            else if (l.Contains(" - CRITICAL - ") && tAtencion < 0) { tAtencion = E.T; Nota("línea crítica en el registro: el programa pide atención"); }
        }

        // 18-dic-2026 (el usuario, tras ver su video: al abrirse la compuerta la plataforma seguía en «Conectando…»):
        // «lista» pide las dos cosas, el motor con sus velas y la plataforma ya a la vista (el programa lo anota en
        // el registro: «Plataforma a la vista»). Si la plataforma tarda de más, se abre igual (TOPE_SIN_PLATAFORMA).
        void MotorListo()
        {
            if (!motorListo) { motorListo = true; tMotorListo = E.T; Nota("motor listo" + (plataforma ? "" : "; falta ver la plataforma")); }
            if (plataforma) Paso(5); else Paso(4);
        }

        bool EsDelPrograma(uint pid)
        {
            if (pid == 0) return false;
            try
            {
                using (Process p = Process.GetProcessById((int)pid))
                    return string.Equals(p.ProcessName, PROGRAMA, StringComparison.OrdinalIgnoreCase) && p.StartTime >= lanzado.AddSeconds(-2);
            }
            catch { return false; }
        }

        void BuscarVentana()
        {
            IntPtr hallada = IntPtr.Zero;
            Nat.EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                if (!Nat.IsWindowVisible(h)) return true;
                Nat.RECT r; if (!Nat.GetWindowRect(h, out r) || r.R - r.L < 700 || r.B - r.T < 400) return true;
                uint pid; Nat.GetWindowThreadProcessId(h, out pid);
                if (!EsDelPrograma(pid)) return true;
                StringBuilder sb = new StringBuilder(80); Nat.GetWindowText(h, sb, 80);
                if (sb.ToString() != Marca.Titulo) return true;
                hallada = h; return false;
            }, IntPtr.Zero);
            if (hallada != IntPtr.Zero)
            {
                hPrograma = hallada; tVentana = E.T;
                Nat.RECT r; Nat.GetWindowRect(hallada, out r);
                Rectangle rr = Rectangle.FromLTRB(r.L, r.T, r.R, r.B);
                Nota("ventana del programa a la vista en " + rr);
                if (!prueba && rr != Bounds && !Nat.IsIconic(hallada)) Bounds = rr;     // encima, calcada
                if (!prueba) QuitarDeLaBarra();
            }
        }

        // Que no queden dos botones en la barra de tareas mientras carga: cuando ya está la ventana del programa,
        // el arrancador quita el suyo.
        [ComImport, Guid("56FDF344-FD6D-11d0-958A-006097C9A090")] class BarraTareas { }
        [ComImport, Guid("56FDF342-FD6D-11d0-958A-006097C9A090"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ITaskbarList { void HrInit(); void AddTab(IntPtr h); void DeleteTab(IntPtr h); void ActivateTab(IntPtr h); void SetActiveAlt(IntPtr h); }
        void QuitarDeLaBarra()
        {
            try { ITaskbarList b = (ITaskbarList)new BarraTareas(); b.HrInit(); b.DeleteTab(Handle); Marshal.ReleaseComObject(b); } catch { }
        }

        // Encima de todo solo mientras lo que el usuario tiene delante es el arrancador o el programa; si se va a otra
        // cosa, el arrancador deja de ir encima de todo, se queda justo delante del programa y vuelve cuando él vuelva a Grace.
        void Orden()
        {
            if (prueba) return;
            IntPtr fg = Nat.GetForegroundWindow();
            if (fg == IntPtr.Zero) return;
            bool mio = mioAnt;
            if (fg != fgAnt)
            {
                uint pid; Nat.GetWindowThreadProcessId(fg, out pid);
                mio = fg == Handle || pid == miPid || EsDelPrograma(pid);
                fgAnt = fg; mioAnt = mio;
            }
            if (mio && !encima) { Nat.SetWindowPos(Handle, Nat.ARRIBA, 0, 0, 0, 0, Nat.SIN_MOVER); encima = true; Nota("encima"); }
            else if (!mio && encima) { Nat.DejarDelante(Handle, hPrograma, fg); encima = false; Nota("delante del programa, sin tapar lo demás (el usuario está en otra cosa)"); }
            else if (!mio && hPrograma != IntPtr.Zero && !Nat.Tapa(Handle, hPrograma)) { Nat.DejarDelante(Handle, hPrograma, fg); Nota("el programa se había puesto delante: vuelvo a taparlo"); }
        }

        void Latido()
        {
            if (cerrando) return;
            E.T = reloj.Elapsed.TotalSeconds;
            if (E.TCompuerta >= 0)
            {
                double p = (E.T - E.TCompuerta) / DURA_COMPUERTA;
                if (p >= 1) { Terminar("compuerta abierta"); return; }
                int an = ClientSize.Width, al = ClientSize.Height, m = al / 2;
                int d = (int)Math.Round(Suave(p) * (al / 2.0 + 4));
                Region rg = new Region(new Rectangle(0, 0, an, Math.Max(0, m - d)));
                rg.Union(new Rectangle(0, m + d, an, Math.Max(0, al - m - d)));
                Region vieja = Region; Region = rg; if (vieja != null) vieja.Dispose();
                Invalidate();
                return;
            }
            if (E.T - tUltMirada >= 0.25)
            {
                tUltMirada = E.T;
                bool hay = hProc != IntPtr.Zero;
                if (hay) LeerRegistro();
                if (hPrograma == IntPtr.Zero && hay) BuscarVentana();
                bool muerto = false;
                try { muerto = hay && Nat.WaitForSingleObject(hProc, 0) == 0 && !Programa.ProgramaAbierto(carpeta); } catch { }
                if (E.Aviso == null && muerto && E.Paso < 5) { E.Aviso = "EL PROGRAMA SE CERRÓ"; E.TPaso[0] = E.T; Nota("el programa se cerró"); }
                if (E.Aviso != null && E.T - E.TPaso[0] > 4 && (!hay || muerto)) { Terminar("aviso mostrado"); return; }
                if (E.Aviso != null && !hay && E.T > 6) { Terminar("sin programa"); return; }
                if (motorListo && !plataforma && E.Paso < 5 && E.T - tMotorListo > TOPE_SIN_PLATAFORMA)
                {
                    Nota("la plataforma tarda de más en verse: se abre igual"); Paso(5);
                }
                // nunca estorbar: si no llega a «lista», se abre igual
                if (E.TLista < 0 && E.Aviso == null)
                {
                    if (tAtencion >= 0 && hPrograma != IntPtr.Zero && E.T - tVentana > 1.5 && E.T - tAtencion > 1.5 && E.T > T_FONDO + 3) Saltar("el programa pide atención");
                    else if (E.Paso >= 1 && E.T - E.TPaso[1] > TOPE_SIN_LISTA && hPrograma != IntPtr.Zero) Saltar("tardó de más en estar lista");
                    else if (E.Paso == 0 && hPrograma != IntPtr.Zero && E.T - tVentana > TOPE_SIN_REGISTRO) Saltar("la ventana está y el registro no dice nada");
                    else if (hPrograma == IntPtr.Zero && E.T > TOPE_SIN_VENTANA) Saltar("la ventana no apareció");
                }
            }
            Orden();
            if (E.TLista >= 0 && E.T - E.TLista >= (E.Saltada ? 0.25 : ESPERA_LISTA) && E.T >= T_FONDO + 0.3) AbrirCompuerta();
            Invalidate();
        }

        void Saltar(string porque)
        {
            if (E.TLista >= 0 || E.TCompuerta >= 0) return;
            Nota("se abre sin esperar: " + porque);
            E.Saltada = true; E.TLista = E.T;
            if (E.T < T_FONDO + 0.3 || hPrograma == IntPtr.Zero) { Terminar("saltada sin ventana o en la entrada"); }
        }

        void AbrirCompuerta()
        {
            if (E.TCompuerta >= 0) return;
            int an = ClientSize.Width, al = ClientSize.Height;
            cuadroFinal = new Bitmap(an, al, PixelFormat.Format32bppPArgb);
            using (Graphics g = Graphics.FromImage(cuadroFinal))
            {
                PintarEscalado(g, an, al, E);
            }
            E.TCompuerta = E.T;
            Nota("se abre la compuerta");
        }

        void Terminar(string porque)
        {
            if (cerrando) return;
            cerrando = true; tic.Stop();
            Nota("fin: " + porque);
            try
            {
                if (!prueba && hPrograma != IntPtr.Zero)
                {
                    IntPtr fg = Nat.GetForegroundWindow(); uint pid; Nat.GetWindowThreadProcessId(fg, out pid);
                    if (fg == Handle || EsDelPrograma(pid)) Nat.SetForegroundWindow(hPrograma);
                }
            }
            catch { }
            Close();
        }

        protected override void OnKeyDown(KeyEventArgs ev)
        {
            if (ev.KeyCode == Keys.Escape) Saltar("Esc");
            base.OnKeyDown(ev);
        }

        Point EnLienzo(Point p) { return new Point(p.X * W / Math.Max(1, ClientSize.Width), p.Y * H / Math.Max(1, ClientSize.Height)); }

        protected override void OnMouseMove(MouseEventArgs ev)
        {
            bool s = zonaSaltar.Contains(EnLienzo(ev.Location)) && E.TLista < 0;
            if (s != E.SobreSaltar) { E.SobreSaltar = s; Cursor = s ? Cursors.Hand : Cursors.Default; }
            base.OnMouseMove(ev);
        }

        protected override void OnMouseDown(MouseEventArgs ev)
        {
            if (ev.Button == MouseButtons.Left && zonaSaltar.Contains(EnLienzo(ev.Location))) Saltar("clic en SALTAR");
            base.OnMouseDown(ev);
        }
    }

    static class Programa
    {
        [STAThread]
        static int Main(string[] args)
        {
            try { Nat.SetProcessDPIAware(); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string carpeta = AppDomain.CurrentDomain.BaseDirectory;

            // modo de fotos (para revisar el dibujo sin abrir ninguna ventana):  --fotos <carpeta de salida>
            if (args.Length >= 2 && args[0] == "--fotos") return Fotos(args[1]);

            if (args.Length >= 2 && args[0] == "--fotos-cuenta") return Eleccion.Fotos(args[1]);

            bool prueba = Environment.GetEnvironmentVariable("GRACE_ARRANQUE_PRUEBA") == "1";
            string bitacora = Environment.GetEnvironmentVariable("GRACE_ARRANQUE_BITACORA");
            bool nuevo;
            using (Mutex m = new Mutex(true, "GRACE_arrancador_" + carpeta.ToLowerInvariant().GetHashCode().ToString("x"), out nuevo))
            {
                if (!nuevo) return 0;            // ya hay una animación de esta misma carpeta en marcha
                // 22-dic-2026: la primera vez (o con --cuenta) se elige con qué cuenta piensa Grace, antes de la animación
                bool cambiar = args.Length >= 1 && args[0] == "--cuenta";
                // 22-dic-2026 (el usuario: «si abro el segundo, abre una nueva app de GRACE»): si ya está abierta, solo se trae al frente
                if (!cambiar && TraerAlFrente(carpeta)) return 0;
                if (cambiar || Eleccion.Falta(carpeta))
                {
                    bool abierta = cambiar && ProgramaAbierto(carpeta);
                    using (Eleccion el = new Eleccion(carpeta, prueba, abierta))
                    {
                        Application.Run(el);
                        if (!el.Listo || abierta) return 0;      // cerró sin elegir, o Grace ya está abierta: no se abre otra
                    }
                }
                Application.Run(new Ventana(carpeta, prueba, string.IsNullOrEmpty(bitacora) ? null : bitacora));
            }
            return 0;
        }

        // Trae al frente la ventana de la Grace de esta carpeta, también si está minimizada o escondida junto al reloj (la «X»
        // no la cierra: la esconde ahí). False si no está abierta. Si el programa está pero no aparece su ventana en unos
        // segundos, es un resto colgado y se abre normal.
        static bool TraerAlFrente(string carpeta)
        {
            bool pedida = false;
            for (int n = 0; n < 24 && ProgramaAbierto(carpeta); n++)
            {
                IntPtr aLaVista = IntPtr.Zero, delReloj = IntPtr.Zero; int suyo = 0;
                Nat.EnumWindows(delegate(IntPtr h, IntPtr l)
                {
                    StringBuilder sb = new StringBuilder(80); Nat.GetWindowText(h, sb, 80);
                    string t = sb.ToString();
                    if (t != Marca.Titulo && t != "QTrayIconMessageWindow") return true;
                    uint pid; Nat.GetWindowThreadProcessId(h, out pid);
                    try { using (Process p = Process.GetProcessById((int)pid)) if (p.ProcessName != Ventana.PROGRAMA || !DeLaCarpeta(p, carpeta)) return true; } catch { return true; }
                    if (t != Marca.Titulo) { delReloj = h; suyo = (int)pid; return true; }
                    if (!Nat.IsWindowVisible(h)) return true;
                    aLaVista = h; return false;
                }, IntPtr.Zero);
                if (aLaVista != IntPtr.Zero)
                {
                    if (Nat.IsIconic(aLaVista)) Nat.ShowWindow(aLaVista, 9);      // SW_RESTORE: vuelve al tamaño que tenía
                    Nat.SetForegroundWindow(aLaVista);
                    return true;
                }
                if (delReloj != IntPtr.Zero && !pedida && n >= 1)
                {
                    // lo mismo que un clic en su ícono de junto al reloj: el aviso que Windows le manda a Qt (WM_APP + 101, NIN_SELECT)
                    Nat.AllowSetForegroundWindow(suyo);
                    Nat.PostMessage(delReloj, 0x8000 + 101, IntPtr.Zero, new IntPtr(0x400));
                    pedida = true;
                }
                System.Threading.Thread.Sleep(250);
            }
            return false;
        }

        static bool DeLaCarpeta(Process p, string carpeta)
        {
            return string.Equals(Path.GetDirectoryName(p.MainModule.FileName).TrimEnd('\\'), carpeta.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
        }

        public static bool ProgramaAbierto(string carpeta)
        {
            foreach (Process p in Process.GetProcessesByName(Ventana.PROGRAMA))
                try { if (DeLaCarpeta(p, carpeta)) return true; } catch { }
            return false;
        }

        static int Fotos(string dir)
        {
            Directory.CreateDirectory(dir);
            Ventana v = new Ventana(AppDomain.CurrentDomain.BaseDirectory, true, null);
            StringBuilder sb = new StringBuilder();
            Action<string, Estado> foto = delegate(string nombre, Estado e)
            {
                using (Bitmap b = new Bitmap(Ventana.W, Ventana.H, PixelFormat.Format32bppPArgb))
                {
                    Stopwatch sw = Stopwatch.StartNew();
                    using (Graphics g = Graphics.FromImage(b)) v.Pintar(g, e);
                    sw.Stop();
                    b.Save(Path.Combine(dir, nombre + ".png"), ImageFormat.Png);
                    sb.AppendLine(string.Format("{0}: {1} ms, {2:0} %", nombre, sw.ElapsedMilliseconds, Ventana.Porcentaje(e)));
                }
            };
            Estado a = new Estado(); a.T = 1.1; foto("f1_arco", a);
            a = new Estado(); a.T = 1.9; foto("f1_arco_casi", a);
            a = new Estado(); a.T = 2.12; foto("f2_chispazo", a);
            a = new Estado(); a.T = 2.6; foto("f2_interferencia", a);
            a = new Estado(); a.T = 3.15; foto("f2_apagando", a);
            a = new Estado(); a.T = 3.75; foto("f3_entrando", a);
            a = new Estado(); a.T = 6; foto("f3_arrancando", a);
            a = new Estado(); a.T = 15; a.Paso = 1; a.TPaso[1] = 8; foto("f3_conectando", a);
            a = new Estado(); a.T = 23.2; a.Paso = 2; a.TPaso[1] = 8; a.TPaso[2] = 23; foto("f3_conectada_parpadeo", a);
            a = new Estado(); a.T = 39; a.Paso = 3; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.Velas = 21; foto("f3_velas", a);
            a = new Estado(); a.T = 42.1; a.Paso = 5; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.TPaso[4] = 41; a.TPaso[5] = 42; a.Velas = 26; a.TLista = 42; foto("f4_lista_entrando", a);
            a = new Estado(); a.T = 43; a.Paso = 5; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.TPaso[4] = 41; a.TPaso[5] = 42; a.Velas = 26; a.TLista = 42; foto("f4_lista", a);
            using (Bitmap cuadro = new Bitmap(Ventana.W, Ventana.H, PixelFormat.Format32bppPArgb))
            {
                using (Graphics g = Graphics.FromImage(cuadro)) v.Pintar(g, a);
                foreach (double p in new[] { 0.15, 0.5 })
                    using (Bitmap b = new Bitmap(Ventana.W, Ventana.H, PixelFormat.Format32bppPArgb))
                    {
                        using (Graphics g = Graphics.FromImage(b)) { g.Clear(Color.FromArgb(255, 40, 60, 40)); v.PintarCompuerta(g, cuadro, p, Ventana.W, Ventana.H); }
                        b.Save(Path.Combine(dir, "f5_compuerta_" + (int)(p * 100) + ".png"), ImageFormat.Png);
                    }
            }
            a = new Estado(); a.T = 40; a.Aviso = "EL PROGRAMA SE CERRÓ"; foto("f6_aviso", a);
            // cuánto cuesta un cuadro de los normales (media de 30)
            a = new Estado(); a.T = 104; a.Paso = 3; a.TPaso[1] = 71; a.TPaso[2] = 86; a.TPaso[3] = 98; a.Velas = 21;
            using (Bitmap b = new Bitmap(Ventana.W, Ventana.H, PixelFormat.Format32bppPArgb))
            using (Graphics g = Graphics.FromImage(b))
            {
                Stopwatch sw = Stopwatch.StartNew();
                for (int i = 0; i < 30; i++) { a.T += 0.033; v.Pintar(g, a); }
                sb.AppendLine("media por cuadro (fase de carga): " + (sw.ElapsedMilliseconds / 30.0).ToString("0.0") + " ms");
                a = new Estado(); a.T = 1.0; sw.Restart();
                for (int i = 0; i < 30; i++) { a.T += 0.03; v.Pintar(g, a); }
                sb.AppendLine("media por cuadro (la G): " + (sw.ElapsedMilliseconds / 30.0).ToString("0.0") + " ms");
                a = new Estado(); a.T = 2.0; sw.Restart();
                for (int i = 0; i < 30; i++) { a.T += 0.03; v.Pintar(g, a); }
                sb.AppendLine("media por cuadro (chispazo): " + (sw.ElapsedMilliseconds / 30.0).ToString("0.0") + " ms");
                a = new Estado(); a.T = 3.0; sw.Restart();
                for (int i = 0; i < 30; i++) { a.T += 0.03; v.Pintar(g, a); }
                sb.AppendLine("media por cuadro (entra el fondo): " + (sw.ElapsedMilliseconds / 30.0).ToString("0.0") + " ms");
            }
            // 18-dic-2026: lo mismo al tamaño de la pantalla, que es como se pinta ahora
            Rectangle z = Screen.PrimaryScreen.WorkingArea;
            if (z == Screen.PrimaryScreen.Bounds) z.Height -= 1;
            Stopwatch prep = Stopwatch.StartNew(); v.PrepararFondo(z.Width, z.Height); prep.Stop();
            sb.AppendLine("pantalla completa · preparar las piezas (una vez): " + prep.ElapsedMilliseconds + " ms");
            a = new Estado(); a.T = 2.12; v.CuadroEscalado(z.Width, z.Height, a, 1, Path.Combine(dir, "g_completa_chispazo.png"));
            a = new Estado(); a.T = 2.6; v.CuadroEscalado(z.Width, z.Height, a, 1, Path.Combine(dir, "g_completa_interferencia.png"));
            a = new Estado(); a.T = 104; a.Paso = 3; a.TPaso[1] = 71; a.TPaso[2] = 86; a.TPaso[3] = 98; a.Velas = 21;
            sb.AppendLine(string.Format("pantalla completa {0}x{1} · fase de carga: {2:0.0} ms por cuadro", z.Width, z.Height,
                v.CuadroEscalado(z.Width, z.Height, a, 30, Path.Combine(dir, "g_completa_carga.png"))));
            a = new Estado(); a.T = 1.0;
            sb.AppendLine(string.Format("pantalla completa · la G: {0:0.0} ms por cuadro", v.CuadroEscalado(z.Width, z.Height, a, 30, Path.Combine(dir, "g_completa_arco.png"))));
            a = new Estado(); a.T = 2.0;
            sb.AppendLine(string.Format("pantalla completa · chispazo: {0:0.0} ms por cuadro", v.CuadroEscalado(z.Width, z.Height, a, 30, null)));
            a = new Estado(); a.T = 3.0;
            sb.AppendLine(string.Format("pantalla completa · entra el fondo: {0:0.0} ms por cuadro", v.CuadroEscalado(z.Width, z.Height, a, 30, null)));
            a = new Estado(); a.T = 43; a.Paso = 5; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.TPaso[4] = 41; a.TPaso[5] = 42; a.Velas = 26; a.TLista = 42;
            sb.AppendLine(string.Format("pantalla completa · lista: {0:0.0} ms por cuadro", v.CuadroEscalado(z.Width, z.Height, a, 20, Path.Combine(dir, "g_completa_lista.png"))));
            // …y sobre el búfer de la ventana de verdad, a tamaño de lienzo y a pantalla completa
            foreach (int modo in new[] { 0, 1 })
            {
                int an = modo == 0 ? Ventana.W : z.Width, al = modo == 0 ? Ventana.H : z.Height;
                a = new Estado(); a.T = 104; a.Paso = 3; a.TPaso[1] = 71; a.TPaso[2] = 86; a.TPaso[3] = 98; a.Velas = 21;
                double c1 = v.CuadroEnBufer(an, al, a, 30);
                a = new Estado(); a.T = 2.0; double c2 = v.CuadroEnBufer(an, al, a, 30);
                a = new Estado(); a.T = 3.0; double c3 = v.CuadroEnBufer(an, al, a, 30);
                a = new Estado(); a.T = 43; a.Paso = 5; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.TPaso[4] = 41; a.TPaso[5] = 42; a.Velas = 26; a.TLista = 42;
                double c4 = v.CuadroEnBufer(an, al, a, 20);
                a = new Estado(); a.T = 42.1; a.Paso = 5; a.TPaso[1] = 8; a.TPaso[2] = 23; a.TPaso[3] = 36; a.TPaso[4] = 41; a.TPaso[5] = 42; a.Velas = 26; a.TLista = 42;
                double c5 = v.CuadroEnBufer(an, al, a, 15);
                sb.AppendLine(string.Format("búfer de ventana {0}x{1} · carga {2:0.0} · chispazo {3:0.0} · entra el fondo {4:0.0} · lista entrando {6:0.0} · lista {5:0.0} ms por cuadro", an, al, c1, c2, c3, c4, c5));
            }
            File.WriteAllText(Path.Combine(dir, "fotos.txt"), sb.ToString(), Encoding.UTF8);
            return 0;
        }
    }
}
