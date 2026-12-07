from __future__ import annotations

import csv
import io
import json
import logging
import re
import threading
from datetime import datetime, timedelta

from flask import Flask, Response, abort, jsonify, render_template, request

from .. import config, db
from ..classificacao import NIVEIS, Classificador
from ..coletores import COLETORES
from ..modelo import normalizar

log = logging.getLogger(__name__)

ORDENS = {
    "coletada": "v.coletada_em DESC, v.id DESC",
    "publicada": "COALESCE(v.publicada_em, v.coletada_em) DESC, v.id DESC",
    "titulo": "lower(v.titulo) ASC, v.id",
}
POR_PAGINA = 50
DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def criar_app(cfg_inicial: dict, caminho_config: str | None = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    banco = cfg_inicial["banco"]
    estado: dict = {"rodando": False, "inicio": None, "fim": None, "resultado": None,
                    "progresso": {}, "pedido": None}
    trava = threading.Lock()

    def cfg_atual() -> dict:
        """Relê o config.yaml (edições valem sem reiniciar); o banco é sempre o inicial."""
        try:
            cfg = config.carregar(caminho_config)
        except Exception:
            log.exception("config.yaml inválido; usando o carregado na inicialização")
            return cfg_inicial
        cfg["banco"] = banco
        return cfg

    def conexao() -> db.Conexao:
        return db.conectar(banco)

    try:
        with conexao() as con:
            n = db.atualizar_classificacao(con, Classificador(cfg_inicial))
            if n:
                log.info("%d vagas classificadas por categoria/nível", n)
    except Exception:
        log.exception("não foi possível preparar o banco agora; tento de novo a cada requisição")

    # ---------- páginas ----------

    @app.get("/")
    def index():
        return render_template("index.html", pagina="painel")

    @app.get("/aplicadas")
    def aplicadas():
        return render_template("aplicadas.html", pagina="aplicadas")

    @app.get("/api/saude")
    def saude():
        try:
            with conexao() as con:
                con.execute("SELECT 1").fetchall()
        except Exception as e:
            return jsonify(ok=False, erro=str(e)), 503
        return jsonify(ok=True, banco="postgresql" if config.eh_postgres(banco) else "sqlite")

    # ---------- opções (categorias, níveis, fontes) ----------

    @app.get("/api/opcoes")
    def opcoes():
        cfg = cfg_atual()
        cls = Classificador(cfg)
        from ..coleta import fontes_ativas
        ativas = fontes_ativas(cfg)
        return jsonify(
            categorias=[{"chave": c.chave, "nome": c.nome, "termos": c.termos,
                         "termos_en": c.termos_en} for c in cls.categorias.values()],
            niveis=[{"chave": k, "nome": v} for k, v in NIVEIS.items()],
            fontes=[{"chave": f, "ativo": f in ativas, "idioma": COLETORES[f].idioma,
                     "max_paginas": int((cfg["fontes"].get(f) or {}).get(
                         "max_paginas", cfg["busca"]["max_paginas"]))}
                    for f in COLETORES],
            padrao={"categorias": cfg["busca"]["categorias"], "niveis": cfg["busca"]["niveis"],
                    "termos_extras": cfg["busca"]["termos_extras"], "fontes": ativas},
            etapas=[{"chave": k, "nome": v} for k, v in db.ETAPAS.items()],
        )

    # ---------- vagas ----------

    @app.get("/api/vagas")
    def listar():
        a = request.args
        where, params = [], []
        if q := a.get("q", "").strip():
            for palavra in normalizar(q).split():
                where.append("v.busca LIKE ?")
                params.append(f"%{palavra}%")
        if fonte := a.get("fonte"):
            where.append("v.fonte = ?")
            params.append(fonte)
        if categoria := a.get("categoria"):
            if categoria == "outras":
                where.append("COALESCE(v.categoria, '') = ''")
            else:
                where.append("v.categoria = ?")
                params.append(categoria)
        if nivel := a.get("nivel"):
            if nivel == "nao_informado":
                where.append("COALESCE(v.senioridade, '') = ''")
            elif nivel in NIVEIS:
                where.append("v.senioridade LIKE ?")
                params.append(f"%{nivel}%")
        if modalidade := a.get("modalidade"):
            if modalidade == "indefinida":
                where.append("COALESCE(v.modalidade, '') = ''")
            else:
                where.append("v.modalidade = ?")
                params.append(modalidade)
        status = a.get("status", "pendentes")
        if status == "pendentes":
            where.append("v.status NOT IN ('descartada', 'aplicada')")
        elif status in db.STATUS_VALIDOS:
            where.append("v.status = ?")
            params.append(status)
        if (dias := a.get("dias", type=int)):
            where.append("v.coletada_em >= ?")
            params.append((datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S"))
        filtro = ("WHERE " + " AND ".join(where)) if where else ""
        ordem = ORDENS.get(a.get("ordem", "coletada"), ORDENS["coletada"])
        pagina = max(1, a.get("pagina", 1, type=int))

        with conexao() as con:
            total = con.execute(f"SELECT COUNT(*) AS n FROM vagas v {filtro}",
                                params).fetchone()["n"]
            linhas = con.execute(
                f"""SELECT v.*, c.id AS candidatura_id, c.aplicada_em, c.etapa
                    FROM vagas v LEFT JOIN candidaturas c ON c.vaga_id = v.id
                    {filtro} ORDER BY {ordem} LIMIT ? OFFSET ?""",
                [*params, POR_PAGINA, (pagina - 1) * POR_PAGINA],
            ).fetchall()
        itens = []
        for r in linhas:
            item = dict(r)
            item.pop("busca", None)
            item["tags"] = json.loads(item["tags"] or "[]")
            itens.append(item)
        return jsonify(total=total, pagina=pagina, por_pagina=POR_PAGINA, itens=itens)

    @app.get("/api/resumo")
    def resumo():
        with conexao() as con:
            ontem = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
            kpi = con.execute(
                """SELECT COUNT(*) AS total,
                          SUM(CASE WHEN coletada_em >= ? THEN 1 ELSE 0 END) AS novas_24h,
                          SUM(CASE WHEN status = 'interesse' THEN 1 ELSE 0 END) AS interesse
                   FROM vagas WHERE status <> 'descartada'""",
                (ontem,),
            ).fetchone()
            candidaturas = con.execute("SELECT COUNT(*) AS n FROM candidaturas").fetchone()["n"]
            por_fonte = con.execute(
                "SELECT fonte, COUNT(*) AS n FROM vagas WHERE status <> 'descartada' "
                "GROUP BY fonte ORDER BY n DESC"
            ).fetchall()
            por_categoria = con.execute(
                "SELECT COALESCE(categoria, '') AS categoria, COUNT(*) AS n FROM vagas "
                "WHERE status <> 'descartada' GROUP BY COALESCE(categoria, '') ORDER BY n DESC"
            ).fetchall()
            inicio_serie = (datetime.now() - timedelta(days=13)).strftime("%Y-%m-%d")
            por_dia = {r["dia"]: r["n"] for r in con.execute(
                "SELECT substr(coletada_em, 1, 10) AS dia, COUNT(*) AS n FROM vagas "
                "WHERE coletada_em >= ? GROUP BY substr(coletada_em, 1, 10)", (inicio_serie,)
            ).fetchall()}
            execucoes = con.execute(
                """SELECT e.* FROM execucoes e
                   JOIN (SELECT fonte, MAX(id) AS id FROM execucoes GROUP BY fonte) u ON u.id = e.id
                   ORDER BY e.fonte"""
            ).fetchall()
        hoje = datetime.now().date()
        serie = []
        for i in range(13, -1, -1):
            dia = (hoje - timedelta(days=i)).isoformat()
            serie.append({"dia": dia, "n": por_dia.get(dia, 0)})
        return jsonify(
            kpi={"total": kpi["total"] or 0, "novas_24h": kpi["novas_24h"] or 0,
                 "interesse": kpi["interesse"] or 0, "candidaturas": candidaturas or 0},
            por_fonte=por_fonte,
            por_categoria=por_categoria,
            por_dia=serie,
            execucoes=execucoes,
            fontes=list(COLETORES),
            # cópia: as threads da coleta alteram o progresso enquanto isto é serializado
            coleta={**estado, "progresso": {k: dict(v) for k, v in
                                            dict(estado["progresso"]).items()}},
        )

    @app.post("/api/vagas/<int:id_vaga>/status")
    def status(id_vaga: int):
        novo = (request.get_json(silent=True) or {}).get("status", "")
        if novo not in db.STATUS_VALIDOS:
            abort(400, "status inválido")
        with conexao() as con:
            if not db.mudar_status(con, id_vaga, novo):
                abort(404)
        return jsonify(ok=True)

    # ---------- coleta ----------

    @app.post("/api/coletar")
    def coletar_agora():
        cfg = cfg_atual()
        cls = Classificador(cfg)
        corpo = request.get_json(silent=True) or {}

        def lista(chave, validos, padrao):
            valor = corpo.get(chave, padrao)
            if not isinstance(valor, list):
                abort(400, f"{chave} deve ser uma lista")
            return [str(x) for x in valor if str(x) in validos]

        categorias = lista("categorias", cls.categorias, cfg["busca"]["categorias"])
        niveis = lista("niveis", NIVEIS, cfg["busca"]["niveis"])
        fontes = lista("fontes", COLETORES, None) if "fontes" in corpo else None
        extras = corpo.get("termos_extras", cfg["busca"]["termos_extras"])
        if not isinstance(extras, list):
            abort(400, "termos_extras deve ser uma lista")
        extras = [" ".join(str(t).split())[:60] for t in extras if str(t).strip()][:20]
        if not categorias and not extras:
            return jsonify(ok=False, motivo="Escolha ao menos um tipo de vaga ou um termo."), 400
        if fontes == []:
            return jsonify(ok=False, motivo="Escolha ao menos um site."), 400

        with trava:
            if estado["rodando"]:
                return jsonify(ok=False, motivo="Já existe uma coleta em andamento."), 409
            estado.update(rodando=True, inicio=db.agora(), fim=None, resultado=None,
                          progresso={}, pedido={"categorias": categorias, "niveis": niveis,
                                                "termos_extras": extras, "fontes": fontes})

        def progresso(fonte: str, dados: dict) -> None:
            estado["progresso"][fonte] = {**estado["progresso"].get(fonte, {}), **dados}

        def rodar():
            from ..coleta import coletar
            try:
                res = coletar(cfg, fontes, categorias=categorias, niveis=niveis,
                              termos_extras=extras, progresso=progresso)
                estado["resultado"] = [r.__dict__ for r in res]
            except BaseException as e:  # SystemExit inclusive (nada para buscar)
                estado["resultado"] = [{"fonte": "-", "erro": str(e)}]
                log.exception("coleta pelo dashboard falhou")
            finally:
                estado["fim"] = db.agora()
                estado["rodando"] = False

        threading.Thread(target=rodar, daemon=True, name="coleta-painel").start()
        return jsonify(ok=True)

    # ---------- candidaturas (vagas aplicadas) ----------

    def validar_candidatura(dados: dict, criando: bool) -> dict:
        limpos = {}
        for campo in db.CAMPOS_CANDIDATURA:
            if campo not in dados:
                continue
            valor = dados[campo]
            valor = "" if valor is None else str(valor).strip()
            limite = 5000 if campo == "observacoes" else 500
            limpos[campo] = valor[:limite]
        if criando or "titulo" in limpos:
            if not limpos.get("titulo"):
                abort(400, "Informe o título da vaga.")
        if limpos.get("etapa") and limpos["etapa"] not in db.ETAPAS:
            abort(400, "Etapa inválida.")
        if limpos.get("aplicada_em") and not DATA.match(limpos["aplicada_em"]):
            abort(400, "Data inválida (use AAAA-MM-DD).")
        if limpos.get("url") and not re.match(r"^https?://", limpos["url"], re.I):
            abort(400, "O link precisa começar com http:// ou https://")
        return limpos

    @app.get("/api/candidaturas")
    def candidaturas():
        with conexao() as con:
            itens = db.listar_candidaturas(con)
        return jsonify(itens=itens)

    @app.post("/api/candidaturas")
    def criar_candidatura():
        dados = validar_candidatura(request.get_json(silent=True) or {}, criando=True)
        with conexao() as con:
            novo = db.criar_candidatura(con, dados)
        return jsonify(ok=True, id=novo), 201

    @app.patch("/api/candidaturas/<int:id_cand>")
    def atualizar_candidatura(id_cand: int):
        dados = validar_candidatura(request.get_json(silent=True) or {}, criando=False)
        with conexao() as con:
            if not db.atualizar_candidatura(con, id_cand, dados):
                abort(404)
        return jsonify(ok=True)

    @app.delete("/api/candidaturas/<int:id_cand>")
    def excluir_candidatura(id_cand: int):
        with conexao() as con:
            if not db.excluir_candidatura(con, id_cand):
                abort(404)
        return jsonify(ok=True)

    @app.get("/api/candidaturas.csv")
    def exportar_candidaturas():
        with conexao() as con:
            itens = db.listar_candidaturas(con)
        saida = io.StringIO()
        colunas = ["aplicada_em", "etapa", "titulo", "empresa", "local", "modalidade", "salario",
                   "fonte", "url", "observacoes"]
        w = csv.writer(saida, delimiter=";")
        w.writerow(colunas)
        for c in itens:
            w.writerow([db.ETAPAS.get(c[k], c[k]) if k == "etapa" else (c[k] or "")
                        for k in colunas])
        return Response("﻿" + saida.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=candidaturas.csv"})

    @app.errorhandler(400)
    @app.errorhandler(404)
    def erro_api(e):
        if request.path.startswith("/api/"):
            return jsonify(ok=False, motivo=e.description), e.code
        return e

    return app
