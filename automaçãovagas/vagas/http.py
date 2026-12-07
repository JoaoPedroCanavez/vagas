from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

import httpx

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


class Bloqueado(Exception):
    """O site recusou a requisição (anti-bot ou limite de requisições)."""


class Http:
    """Cliente HTTP com intervalo mínimo por site e novas tentativas."""

    def __init__(self, atraso: float = 1.5, timeout: float = 30, tentativas: int = 3):
        self.atraso = atraso
        self.tentativas = max(1, tentativas)
        self._ultimo: dict[str, float] = {}
        self._atraso_host: dict[str, float] = {}
        self.cliente = httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
                "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            },
            follow_redirects=True,
            timeout=timeout,
        )

    def definir_atraso(self, host: str, segundos: float) -> None:
        self._atraso_host[host] = segundos

    def _esperar(self, host: str) -> None:
        atraso = self._atraso_host.get(host, self.atraso)
        decorrido = time.monotonic() - self._ultimo.get(host, 0)
        if decorrido < atraso:
            time.sleep(atraso - decorrido)
        self._ultimo[host] = time.monotonic()

    def get(self, url: str, params: dict | None = None) -> httpx.Response:
        host = urlparse(url).netloc
        ultimo_erro: Exception | None = None
        for tentativa in range(1, self.tentativas + 1):
            self._esperar(host)
            try:
                r = self.cliente.get(url, params=params)
            except httpx.HTTPError as e:
                ultimo_erro = e
                log.warning("%s: erro de rede (%s), tentativa %d", host, e, tentativa)
                time.sleep(2 * tentativa)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                espera = 5 * tentativa * (3 if r.status_code == 429 else 1)
                log.warning("%s: HTTP %d, nova tentativa em %ds", host, r.status_code, espera)
                ultimo_erro = Bloqueado(f"HTTP {r.status_code} em {host}")
                time.sleep(espera)
                continue
            if r.status_code == 403:
                raise Bloqueado(f"HTTP 403 em {host} (acesso automatizado bloqueado)")
            r.raise_for_status()
            return r
        assert ultimo_erro is not None
        raise ultimo_erro

    def texto(self, url: str, params: dict | None = None) -> str:
        """HTML decodificado: alguns sites declaram UTF-8 mas mandam Latin-1."""
        conteudo = self.get(url, params).content
        try:
            return conteudo.decode("utf-8")
        except UnicodeDecodeError:
            return conteudo.decode("cp1252", errors="replace")

    def json(self, url: str, params: dict | None = None):
        return self.get(url, params).json()

    def fechar(self) -> None:
        self.cliente.close()
