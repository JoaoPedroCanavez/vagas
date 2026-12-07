// Inicia (ou para) a automação de vagas: Docker Desktop -> docker compose (PostgreSQL + painel)
// -> abre o painel no navegador.
// Compilado por scripts\gerar_exe.ps1 em "Iniciar Vagas.exe" e "Parar Vagas.exe" (/define:PARAR).
// C# 5, para compilar com o csc.exe que vem com o Windows (.NET Framework 4).
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;

static class Lancador
{
    const string Painel = "http://127.0.0.1:8050";

    static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.Title = "Automação de vagas";
        bool parar = false;
#if PARAR
        parar = true;
#endif
        foreach (string a in args)
        {
            string x = a.Trim().TrimStart('-', '/').ToLowerInvariant();
            if (x == "parar" || x == "stop") parar = true;
        }

        int codigo;
        try
        {
            codigo = parar ? Parar() : Iniciar();
        }
        catch (Exception e)
        {
            Erro("Erro inesperado: " + e.Message);
            codigo = 1;
        }

        Console.WriteLine();
        if (codigo != 0)
        {
            Console.WriteLine("Pressione Enter para fechar.");
            Console.ReadLine();
        }
        else
        {
            Console.WriteLine("Esta janela fecha sozinha em alguns segundos.");
            Thread.Sleep(6000);
        }
        return codigo;
    }

    // ---------- iniciar / parar ----------

    static int Iniciar()
    {
        Titulo("Automação de vagas: iniciando");
        string raiz = Raiz();
        if (raiz == null) return 1;

        Passo(1, 4, "Verificando o Docker");
        if (!GarantirDocker()) return 1;

        Passo(2, 4, "Subindo o banco de dados e a aplicação (docker compose up)");
        int r = Executar("docker", "compose up -d --build", raiz);
        if (r != 0)
        {
            Erro("O docker compose falhou (código " + r + "). Veja as mensagens acima.");
            return 1;
        }

        Passo(3, 4, "Aguardando o painel responder");
        if (!EsperarPainel(TimeSpan.FromMinutes(2)))
        {
            Erro("O painel não respondeu em 2 minutos. Para ver o motivo, rode na pasta do projeto:\n" +
                 "   docker compose logs app");
            return 1;
        }

        Passo(4, 4, "Abrindo " + Painel);
        try
        {
            Process.Start(new ProcessStartInfo(Painel) { UseShellExecute = true });
        }
        catch (Exception)
        {
            Console.WriteLine("   Não consegui abrir o navegador; acesse " + Painel);
        }
        Ok("Pronto! Banco de dados e painel rodando em " + Painel);
        Console.WriteLine("   Para desligar tudo, use \"Parar Vagas.exe\". Os dados ficam salvos.");
        return 0;
    }

    static int Parar()
    {
        Titulo("Automação de vagas: parando");
        string raiz = Raiz();
        if (raiz == null) return 1;
        if (Silencioso("docker", "info", 30) != 0)
        {
            Ok("O Docker não está rodando, então a aplicação já está parada.");
            return 0;
        }
        int r = Executar("docker", "compose stop", raiz);
        if (r != 0)
        {
            Erro("O docker compose stop falhou (código " + r + ").");
            return 1;
        }
        Ok("Parado. As vagas e candidaturas continuam salvas no banco (volume do Docker).");
        return 0;
    }

    // ---------- docker ----------

    static bool GarantirDocker()
    {
        if (Silencioso("docker", "--version", 30) == -1)
        {
            Erro("Docker não encontrado. Instale o Docker Desktop:\n   https://www.docker.com/products/docker-desktop/");
            return false;
        }
        if (Silencioso("docker", "info", 30) == 0)
        {
            Console.WriteLine("   O Docker já está rodando.");
            return true;
        }

        string desktop = LocalizarDockerDesktop();
        if (desktop == null)
        {
            Erro("O Docker não está rodando e não encontrei o Docker Desktop. Abra-o e tente de novo.");
            return false;
        }
        Console.WriteLine("   Abrindo o Docker Desktop (pode levar um ou dois minutos)");
        Process.Start(new ProcessStartInfo(desktop) { UseShellExecute = true });
        DateTime limite = DateTime.Now.AddMinutes(4);
        Console.Write("   ");
        while (DateTime.Now < limite)
        {
            Thread.Sleep(3000);
            Console.Write(".");
            if (Silencioso("docker", "info", 30) == 0)
            {
                Console.WriteLine();
                Console.WriteLine("   Docker pronto.");
                return true;
            }
        }
        Console.WriteLine();
        Erro("O Docker não ficou pronto em 4 minutos. Confira o Docker Desktop e tente de novo.");
        return false;
    }

    static string LocalizarDockerDesktop()
    {
        string[] bases = {
            Environment.GetEnvironmentVariable("ProgramW6432"),
            Environment.GetEnvironmentVariable("ProgramFiles"),
            Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "", "Programs"),
        };
        foreach (string b in bases)
        {
            if (string.IsNullOrEmpty(b)) continue;
            string caminho = Path.Combine(b, @"Docker\Docker\Docker Desktop.exe");
            if (File.Exists(caminho)) return caminho;
        }
        return null;
    }

    static bool EsperarPainel(TimeSpan tempo)
    {
        DateTime limite = DateTime.Now + tempo;
        Console.Write("   ");
        while (DateTime.Now < limite)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(Painel + "/api/saude");
                req.Timeout = 3000;
                req.Proxy = null;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    if (resp.StatusCode == HttpStatusCode.OK)
                    {
                        Console.WriteLine();
                        return true;
                    }
                }
            }
            catch (WebException) { }
            Console.Write(".");
            Thread.Sleep(2000);
        }
        Console.WriteLine();
        return false;
    }

    // ---------- processos ----------

    // Pasta do projeto: a do exe (ou acima dela); se o exe foi copiado para outro lugar,
    // usa a pasta em que ele foi gerado (Caminho.Projeto, escrito por gerar_exe.ps1).
    static string Raiz()
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        for (int i = 0; i < 3 && dir != null; i++)
        {
            if (File.Exists(Path.Combine(dir, "docker-compose.yml"))) return dir;
            DirectoryInfo pai = Directory.GetParent(dir.TrimEnd('\\', '/'));
            dir = pai == null ? null : pai.FullName;
        }
        if (File.Exists(Path.Combine(Caminho.Projeto, "docker-compose.yml"))) return Caminho.Projeto;
        Erro("Não encontrei o docker-compose.yml. Deixe este programa na pasta do projeto\n" +
             "   (ou crie um atalho para ele) e tente de novo.");
        return null;
    }

    // Roda mostrando a saída nesta janela. Retorna o código de saída.
    static int Executar(string programa, string argumentos, string pasta)
    {
        ProcessStartInfo info = new ProcessStartInfo(programa, argumentos);
        info.UseShellExecute = false;
        info.WorkingDirectory = pasta;
        using (Process p = Process.Start(info))
        {
            p.WaitForExit();
            return p.ExitCode;
        }
    }

    // Roda sem mostrar nada. Retorna o código de saída, -1 se o programa não existe, -2 se travou.
    static int Silencioso(string programa, string argumentos, int segundos)
    {
        ProcessStartInfo info = new ProcessStartInfo(programa, argumentos);
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.RedirectStandardOutput = true;
        info.RedirectStandardError = true;
        try
        {
            using (Process p = Process.Start(info))
            {
                p.OutputDataReceived += delegate { };
                p.ErrorDataReceived += delegate { };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                if (!p.WaitForExit(segundos * 1000))
                {
                    try { p.Kill(); } catch (Exception) { }
                    return -2;
                }
                return p.ExitCode;
            }
        }
        catch (Win32Exception)
        {
            return -1;
        }
    }

    // ---------- mensagens ----------

    static void Titulo(string texto)
    {
        Console.ForegroundColor = ConsoleColor.Cyan;
        Console.WriteLine(texto);
        Console.WriteLine(new string('=', texto.Length));
        Console.ResetColor();
    }

    static void Passo(int n, int total, string texto)
    {
        Console.WriteLine();
        Console.ForegroundColor = ConsoleColor.White;
        Console.WriteLine("[" + n + "/" + total + "] " + texto);
        Console.ResetColor();
    }

    static void Ok(string texto)
    {
        Console.WriteLine();
        Console.ForegroundColor = ConsoleColor.Green;
        Console.WriteLine(texto);
        Console.ResetColor();
    }

    static void Erro(string texto)
    {
        Console.WriteLine();
        Console.ForegroundColor = ConsoleColor.Red;
        Console.WriteLine(texto);
        Console.ResetColor();
    }
}
