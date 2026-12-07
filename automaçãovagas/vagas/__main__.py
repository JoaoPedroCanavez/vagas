"""Linha de comando.

    python -m vagas coletar                       # categorias e níveis do config.yaml
    python -m vagas coletar -c analista -n pleno  # só analistas plenos
    python -m vagas coletar -t react -f gupy      # só um termo avulso, num site
    python -m vagas testar nerdin "analista de dados pleno"   # mostra sem gravar
    python -m vagas dashboard                     # painel em http://127.0.0.1:8050
    python -m vagas importar data/vagas.db        # copia um banco SQLite antigo
    python -m vagas reclassificar                 # refaz categoria/nível de todas as vagas
"""
from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

from . import config
from .config import RAIZ


def configurar_log(verboso: bool) -> None:
    pasta = RAIZ / "logs"
    pasta.mkdir(exist_ok=True)
    arquivo = RotatingFileHandler(pasta / "coleta.log", maxBytes=2_000_000, backupCount=3,
                                  encoding="utf-8")
    handlers: list[logging.Handler] = [arquivo]
    if sys.stdout is not None:  # pythonw (agendador) não tem console
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.DEBUG if verboso else logging.INFO,
        format="%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s",
        handlers=handlers,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(prog="vagas", description="Captação automática de vagas")
    p.add_argument("--config", help="caminho do config.yaml")
    p.add_argument("-v", "--verboso", action="store_true")
    sub = p.add_subparsers(dest="comando", required=True)

    c = sub.add_parser("coletar", help="busca vagas e grava no banco")
    c.add_argument("-f", "--fonte", action="append", help="fonte específica (pode repetir)")
    c.add_argument("-c", "--categoria", action="append",
                   help="categoria de config.yaml (pode repetir). Padrão: busca.categorias")
    c.add_argument("-n", "--nivel", action="append", choices=["junior", "pleno", "senior"],
                   help="nível (pode repetir). Padrão: busca.niveis")
    c.add_argument("-t", "--termo", action="append",
                   help="termo avulso (pode repetir). Sem -c, busca só os termos")

    t = sub.add_parser("testar", help="mostra as vagas de uma fonte sem gravar")
    t.add_argument("fonte")
    t.add_argument("termo")
    t.add_argument("-n", type=int, default=10, help="quantas mostrar")

    d = sub.add_parser("dashboard", help="abre o painel web")
    d.add_argument("--host")
    d.add_argument("--porta", type=int)

    i = sub.add_parser("importar", help="copia vagas e candidaturas de um arquivo SQLite")
    i.add_argument("arquivo", nargs="?", default=str(RAIZ / "data" / "vagas.db"))

    sub.add_parser("reclassificar", help="refaz categoria e nível de todas as vagas do banco")

    args = p.parse_args(argv)
    configurar_log(args.verboso)
    cfg = config.carregar(args.config)

    if args.comando == "coletar":
        from .coleta import coletar
        categorias = args.categoria
        if categorias is None and args.termo:
            categorias = []
        resultados = coletar(cfg, args.fonte, categorias=categorias, niveis=args.nivel,
                             termos_extras=args.termo)
        print("\nResumo:")
        for r in resultados:
            status = f"ERRO: {r.erro}" if r.erro else "ok"
            print(f"  {r.fonte:<13} encontradas={r.encontradas:<4} aceitas={r.aceitas:<4} "
                  f"novas={r.novas:<4} {status}")
        return 1 if resultados and all(r.erro for r in resultados) else 0

    if args.comando == "testar":
        from .classificacao import Classificador
        from .coleta import criar_http
        from .coletores import COLETORES
        if args.fonte not in COLETORES:
            print(f"Fonte desconhecida. Disponíveis: {', '.join(COLETORES)}")
            return 2
        cls = Classificador(cfg)
        http = criar_http(cfg)
        coletor = COLETORES[args.fonte](http, cfg["fontes"].get(args.fonte) or {}, 1)
        n = 0
        for v in coletor.coletar([args.termo]):
            n += 1
            cls.classificar(v)
            print(f"- {v.titulo} | {v.empresa} | {v.local} | {v.modalidade or '?'} | "
                  f"{v.salario or '-'} | {v.publicada_em or '-'}\n"
                  f"  categoria={v.categoria or '-'} nivel={v.senioridade or '-'}  {v.url}")
            if n >= args.n:
                break
        http.fechar()
        print(f"\n{n} vagas" + (f" | erros: {coletor.erros}" if coletor.erros else ""))
        return 0 if n else 1

    if args.comando == "dashboard":
        from .dashboard.app import criar_app
        dcfg = cfg["dashboard"]
        app = criar_app(cfg, args.config)
        host = args.host or dcfg.get("host", "127.0.0.1")
        porta = args.porta or dcfg.get("porta", 8050)
        print(f"Dashboard em http://{'127.0.0.1' if host == '0.0.0.0' else host}:{porta}")
        try:
            from waitress import serve
        except ImportError:
            app.run(host=host, port=porta, debug=False)
        else:
            serve(app, host=host, port=porta, threads=8)
        return 0

    if args.comando == "importar":
        from . import db
        from .classificacao import Classificador
        with db.conectar(cfg["banco"]) as con:
            total = db.importar_sqlite(con, args.arquivo)
            db.atualizar_classificacao(con, Classificador(cfg))
        print(f"Importado de {args.arquivo}: {total['vagas']} vagas novas, "
              f"{total['execucoes']} execuções, {total['candidaturas']} candidaturas.")
        return 0

    if args.comando == "reclassificar":
        from . import db
        from .classificacao import Classificador
        with db.conectar(cfg["banco"]) as con:
            n = db.atualizar_classificacao(con, Classificador(cfg), todas=True)
        print(f"{n} vagas reclassificadas.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
