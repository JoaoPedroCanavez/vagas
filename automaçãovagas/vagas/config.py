from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CONFIG_PADRAO = RAIZ / "config.yaml"
BANCO_PADRAO = "data/vagas.db"


def eh_postgres(banco: str) -> bool:
    return banco.startswith(("postgres://", "postgresql://"))


def caminho_config(caminho: str | Path | None = None) -> Path:
    """Arquivo de configuração: argumento > variável VAGAS_CONFIG > config.yaml do projeto."""
    return Path(caminho or os.environ.get("VAGAS_CONFIG") or CONFIG_PADRAO)


def carregar(caminho: str | Path | None = None) -> dict[str, Any]:
    with open(caminho_config(caminho), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    cfg.setdefault("categorias", {})
    cfg["categorias"] = cfg["categorias"] or {}
    cfg.setdefault("palavras_ti", [])

    busca = cfg.setdefault("busca", {}) or {}
    cfg["busca"] = busca
    # Versões antigas tinham só "termos": viram termos avulsos.
    antigos = busca.pop("termos", None) or []
    busca["termos_extras"] = list(busca.get("termos_extras") or antigos)
    if busca.get("categorias") is None:
        busca["categorias"] = list(cfg["categorias"])
    busca["niveis"] = list(busca.get("niveis") or [])
    busca.setdefault("max_paginas", 2)

    cfg.setdefault("filtros", {})
    cfg.setdefault("fontes", {})
    cfg.setdefault("http", {})
    cfg.setdefault("dashboard", {})

    # VAGAS_BANCO (usado no Docker) tem prioridade sobre o config.yaml.
    banco = str(os.environ.get("VAGAS_BANCO") or cfg.get("banco") or BANCO_PADRAO)
    if not eh_postgres(banco):
        caminho_banco = Path(banco)
        banco = str(caminho_banco if caminho_banco.is_absolute() else RAIZ / caminho_banco)
    cfg["banco"] = banco
    return cfg
