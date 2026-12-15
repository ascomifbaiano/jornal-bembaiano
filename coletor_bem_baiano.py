"""Coletor do Jornal Bem Baiano: matérias dos portais WordPress do IF Baiano.

Modos de uso:
    python coletor_bem_baiano.py --modo completo      # base inicial, da mais antiga à mais recente
    python coletor_bem_baiano.py --modo incremental   # só o publicado ou alterado desde a última coleta
    python coletor_bem_baiano.py --marcas             # baixa as marcas das unidades para assets/marcas/
    python coletor_bem_baiano.py --modo completo --dry-run   # coleta e resume, sem gravar

Saída:
    data/noticias/AAAA/AAAA-MM.json   matérias do mês, da mais recente para a mais antiga
    data/indice.json                  meses, totais por unidade, marcas e data da última coleta
    data/recentes.json                as 300 matérias mais recentes, para a capa

Reserva paga: se a variável SCRAPER_API_KEY existir e o portal recusar o acesso direto
depois de todas as tentativas, o pedido passa pelo ScraperAPI. Sem bloqueio, nenhum
crédito é gasto.

Autor: Yuri Luna (YLuna85 LABs) para a DICOM do IF Baiano.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlencode

import requests

RAIZ = Path(__file__).resolve().parent
DIR_DADOS = RAIZ / "data"
DIR_NOTICIAS = DIR_DADOS / "noticias"
ARQ_INDICE = DIR_DADOS / "indice.json"
ARQ_RECENTES = DIR_DADOS / "recentes.json"
DIR_MARCAS = RAIZ / "assets" / "marcas"

URL_MARCAS = "https://ifbaiano.edu.br/portal/wp-content/uploads/2024/11/"
URL_SCRAPER = "https://api.scraperapi.com/"
POR_PAGINA = 100
TOTAL_RECENTES = 300
PAUSA_S = 1.0
TENTATIVAS = 4
TIMEOUT_S = 40
FOLGA_INCREMENTAL = timedelta(days=2)
FUSO_BAHIA = timezone(timedelta(hours=-3))
CABECALHOS = {"User-Agent": "JornalBemBaiano/2.0 (DICOM IF Baiano)"}
CAMPOS_API = "id,date,modified,link,title,excerpt,content,featured_media,_links,_embedded"

# Regra de réplica: a matéria da unidade repete uma da Reitoria publicada até
# 15 dias antes (ou até 2 dias depois, quando a unidade publica primeiro).
REPLICA_ANTES = timedelta(days=15)
REPLICA_DEPOIS = timedelta(days=2)
LIMIAR_TITULO = 0.85
LIMIAR_TITULO_TEXTO_IGUAL = 0.60
DISTANCIA_TEXTO = 12
DISTANCIA_TEXTO_IGUAL = 3
PALAVRAS_ASSINATURA = 80


@dataclass(frozen=True)
class Unidade:
    slug: str
    nome: str
    base: str

    @property
    def prefixo_marca(self) -> str:
        if self.slug == "reitoria":
            return "marca-if-baiano"
        return f"marca-if-baiano-campus-{self.slug}"


UNIDADES: tuple[Unidade, ...] = (
    Unidade("reitoria", "Reitoria", "https://ifbaiano.edu.br/portal"),
    Unidade("alagoinhas", "Alagoinhas", "https://www.ifbaiano.edu.br/unidades/alagoinhas"),
    Unidade("bom-jesus-da-lapa", "Bom Jesus da Lapa", "https://www.ifbaiano.edu.br/unidades/lapa"),
    Unidade("catu", "Catu", "https://www.ifbaiano.edu.br/unidades/catu"),
    Unidade("governador-mangabeira", "Governador Mangabeira", "https://www.ifbaiano.edu.br/unidades/gmb"),
    Unidade("guanambi", "Guanambi", "https://www.ifbaiano.edu.br/unidades/guanambi"),
    Unidade("itaberaba", "Itaberaba", "https://www.ifbaiano.edu.br/unidades/itaberaba"),
    Unidade("itapetinga", "Itapetinga", "https://www.ifbaiano.edu.br/unidades/itapetinga"),
    Unidade("santa-ines", "Santa Inês", "https://www.ifbaiano.edu.br/unidades/santaines"),
    Unidade("senhor-do-bonfim", "Senhor do Bonfim", "https://www.ifbaiano.edu.br/unidades/bonfim"),
    Unidade("serrinha", "Serrinha", "https://www.ifbaiano.edu.br/unidades/serrinha"),
    Unidade("teixeira-de-freitas", "Teixeira de Freitas", "https://www.ifbaiano.edu.br/unidades/teixeira"),
    Unidade("urucuca", "Uruçuca", "https://www.ifbaiano.edu.br/unidades/urucuca"),
    Unidade("valenca", "Valença", "https://www.ifbaiano.edu.br/unidades/valenca"),
    Unidade("xique-xique", "Xique-Xique", "https://www.ifbaiano.edu.br/unidades/xique-xique"),
)

VARIANTES_MARCA: tuple[str, ...] = ("horizontal", "horizontal-branca", "vertical", "vertical-branca")


class ErroColeta(RuntimeError):
    """Falha de acesso que persistiu depois de todas as tentativas."""


class Acesso:
    """Faz os pedidos HTTP, com novas tentativas e a reserva do ScraperAPI."""

    def __init__(self) -> None:
        self.sessao = requests.Session()
        self.sessao.headers.update(CABECALHOS)
        self.chave_scraper = os.environ.get("SCRAPER_API_KEY", "").strip()
        self.creditos_scraper = 0

    def __enter__(self) -> "Acesso":
        return self

    def __exit__(self, *_: object) -> None:
        self.sessao.close()

    def obter_pagina(self, url: str) -> list[dict[str, Any]]:
        """Devolve a lista de posts da página; lista vazia quando a página passa do fim."""
        ultimo_erro = ""
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                resposta = self.sessao.get(url, timeout=TIMEOUT_S)
            except (requests.ConnectionError, requests.Timeout) as erro:
                ultimo_erro = f"{type(erro).__name__}: {erro}"
            else:
                resultado = self._interpretar(resposta, url)
                if resultado is not None:
                    return resultado
                ultimo_erro = f"HTTP {resposta.status_code}"
            time.sleep(2 ** tentativa)

        if self.chave_scraper:
            return self._via_scraper(url)
        raise ErroColeta(f"{ultimo_erro} em {url}")

    @staticmethod
    def _interpretar(resposta: requests.Response, url: str) -> list[dict[str, Any]] | None:
        """Lista de posts, lista vazia no fim da paginação ou None quando vale tentar de novo."""
        if resposta.status_code == 400 and "rest_post_invalid_page_number" in resposta.text:
            return []
        if resposta.status_code in (403, 429) or resposta.status_code >= 500:
            return None
        if resposta.status_code != 200:
            raise ErroColeta(f"HTTP {resposta.status_code} em {url}")
        try:
            dados = resposta.json()
        except requests.JSONDecodeError:
            return None
        if not isinstance(dados, list):
            raise ErroColeta(f"resposta inesperada em {url}")
        return dados

    def obter_html(self, url: str) -> str:
        """Página pública da matéria; texto vazio se não abrir, porque a imagem é opcional."""
        try:
            resposta = self.sessao.get(url, timeout=TIMEOUT_S)
        except requests.RequestException as erro:
            print(f"  página não lida: {url} ({type(erro).__name__})")
            return ""
        if resposta.status_code != 200:
            print(f"  página não lida: {url} (HTTP {resposta.status_code})")
            return ""
        return resposta.text

    def _via_scraper(self, url: str) -> list[dict[str, Any]]:
        self.creditos_scraper += 1
        print(f"  reserva ScraperAPI acionada para {url}")
        try:
            resposta = self.sessao.get(
                URL_SCRAPER, params={"api_key": self.chave_scraper, "url": url}, timeout=90
            )
        except (requests.ConnectionError, requests.Timeout) as erro:
            raise ErroColeta(f"ScraperAPI falhou: {type(erro).__name__}") from erro
        resultado = self._interpretar(resposta, url)
        if resultado is None:
            raise ErroColeta(f"ScraperAPI devolveu HTTP {resposta.status_code} para {url}")
        return resultado

    def baixar_arquivo(self, url: str, destino: Path) -> bool:
        try:
            resposta = self.sessao.get(url, timeout=TIMEOUT_S)
        except (requests.ConnectionError, requests.Timeout) as erro:
            print(f"  falha ao baixar {url}: {type(erro).__name__}")
            return False
        if resposta.status_code != 200 or not resposta.content.startswith(b"\x89PNG"):
            print(f"  marca indisponível: {url} (HTTP {resposta.status_code})")
            return False
        destino.write_bytes(resposta.content)
        return True


# ---------------------------------------------------------------- texto


def limpar_html(texto: str) -> str:
    sem_tags = re.sub(r"<[^>]+>", " ", texto or "")
    return re.sub(r"\s+", " ", html.unescape(sem_tags)).strip()


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", sem_acento.lower())).strip()


def resumir(texto: str, limite: int = 240) -> str:
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(" ", 1)[0]
    return corte.rstrip(" ,;:.") + "…"


def assinatura_texto(texto: str) -> str:
    """SimHash de 64 bits das primeiras palavras: textos parecidos dão assinaturas próximas."""
    palavras = normalizar(texto).split()[:PALAVRAS_ASSINATURA]
    trechos = [" ".join(palavras[i:i + 3]) for i in range(max(1, len(palavras) - 2))]
    pesos = [0] * 64
    for trecho in trechos:
        valor = int.from_bytes(hashlib.blake2b(trecho.encode(), digest_size=8).digest(), "big")
        for bit in range(64):
            pesos[bit] += 1 if valor >> bit & 1 else -1
    assinatura = sum(1 << bit for bit in range(64) if pesos[bit] > 0)
    return f"{assinatura:016x}"


def distancia(assinatura_a: str, assinatura_b: str) -> int:
    return (int(assinatura_a, 16) ^ int(assinatura_b, 16)).bit_count()


# ---------------------------------------------------------------- coleta


def imagem_destacada(item: dict[str, Any]) -> str:
    midias = item.get("_embedded", {}).get("wp:featuredmedia") or []
    if not midias or not isinstance(midias[0], dict):
        return ""
    midia = midias[0]
    tamanhos = (midia.get("media_details") or {}).get("sizes") or {}
    for nome in ("medium_large", "large", "full"):
        url = (tamanhos.get(nome) or {}).get("source_url")
        if url:
            return url
    return midia.get("source_url") or ""


def imagem_da_pagina(pagina: str) -> str:
    """Imagem destacada exibida na página, para quando a API nega acesso à mídia."""
    for tag in re.findall(r"<img\b[^>]*>", pagina):
        if "wp-post-image" not in tag:
            continue
        endereco = re.search(r'\ssrc="(https?://[^"]+)"', tag)
        if endereco:
            return html.unescape(endereco.group(1))
    return ""


def montar_materia(item: dict[str, Any], unidade: Unidade) -> dict[str, Any]:
    titulo = limpar_html(item.get("title", {}).get("rendered", ""))
    texto = limpar_html(item.get("content", {}).get("rendered", ""))
    resumo = limpar_html(item.get("excerpt", {}).get("rendered", ""))
    return {
        "id": f"{unidade.slug}-{item['id']}",
        "unidade": unidade.slug,
        "titulo": titulo,
        "link": item.get("link", ""),
        "data": item.get("date", ""),
        "modificado": item.get("modified", ""),
        "resumo": resumir(resumo or texto),
        "imagem": imagem_destacada(item),
        "leitura_min": max(1, round(len(texto.split()) / 200)),
        "assinatura": assinatura_texto(texto or f"{titulo} {resumo}"),
        "replica_de": None,
    }


def coletar_unidade(acesso: Acesso, unidade: Unidade, desde: str | None) -> Iterator[dict[str, Any]]:
    pagina = 1
    while True:
        parametros: dict[str, Any] = {
            "per_page": POR_PAGINA,
            "page": pagina,
            "orderby": "date",
            "order": "asc",
            "_embed": "wp:featuredmedia",
            "_fields": CAMPOS_API,
        }
        if desde:
            parametros["modified_after"] = desde
        itens = acesso.obter_pagina(f"{unidade.base}/wp-json/wp/v2/posts?{urlencode(parametros)}")
        for item in itens:
            materia = montar_materia(item, unidade)
            if not materia["imagem"] and item.get("featured_media"):
                materia["imagem"] = imagem_da_pagina(acesso.obter_html(materia["link"]))
                time.sleep(PAUSA_S)
            yield materia
        if len(itens) < POR_PAGINA:
            return
        pagina += 1
        time.sleep(PAUSA_S)


# ---------------------------------------------------------------- base


def ler_json(caminho: Path) -> Any:
    with caminho.open(encoding="utf-8") as arquivo:
        return json.load(arquivo)


def gravar_json(caminho: Path, dados: Any) -> bool:
    """Grava só quando o conteúdo muda, para manter o histórico do Git limpo."""
    texto = json.dumps(dados, ensure_ascii=False, indent=1) + "\n"
    if caminho.exists() and caminho.read_text(encoding="utf-8") == texto:
        return False
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    return True


def carregar_base() -> dict[str, dict[str, Any]]:
    base: dict[str, dict[str, Any]] = {}
    for arquivo in sorted(DIR_NOTICIAS.glob("*/*.json")):
        for materia in ler_json(arquivo):
            base[materia["id"]] = materia
    return base


def marcar_replicas(base: dict[str, dict[str, Any]]) -> Counter[str]:
    """Aponta, em cada matéria de unidade que repete a Reitoria, o id da original."""
    originais = sorted(
        (m for m in base.values() if m["unidade"] == "reitoria" and m["data"]),
        key=lambda m: m["data"],
    )
    datas = [datetime.fromisoformat(m["data"]) for m in originais]
    titulos = [normalizar(m["titulo"]) for m in originais]
    contagem: Counter[str] = Counter()

    for materia in base.values():
        materia["replica_de"] = None
        if materia["unidade"] == "reitoria" or not materia["data"]:
            continue
        quando = datetime.fromisoformat(materia["data"])
        inicio = bisect.bisect_left(datas, quando - REPLICA_ANTES)
        fim = bisect.bisect_right(datas, quando + REPLICA_DEPOIS)
        titulo = normalizar(materia["titulo"])
        melhor: tuple[float, str] | None = None
        for i in range(inicio, fim):
            semelhanca = SequenceMatcher(None, titulo, titulos[i]).ratio()
            dist = distancia(materia["assinatura"], originais[i]["assinatura"])
            replica = (semelhanca >= LIMIAR_TITULO and dist <= DISTANCIA_TEXTO) or (
                semelhanca >= LIMIAR_TITULO_TEXTO_IGUAL and dist <= DISTANCIA_TEXTO_IGUAL
            )
            if replica and (melhor is None or semelhanca > melhor[0]):
                melhor = (semelhanca, originais[i]["id"])
        if melhor:
            materia["replica_de"] = melhor[1]
            contagem[materia["unidade"]] += 1
    return contagem


def caminhos_marca(unidade: Unidade) -> dict[str, str]:
    return {v.replace("-", "_"): f"assets/marcas/{unidade.slug}-{v}.png" for v in VARIANTES_MARCA}


def gravar_base(base: dict[str, dict[str, Any]], coleta_ate: str) -> int:
    por_mes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for materia in base.values():
        por_mes[materia["data"][:7] or "sem-data"].append(materia)

    alterados = 0
    meses: list[dict[str, Any]] = []
    for mes in sorted(por_mes, reverse=True):
        lista = sorted(por_mes[mes], key=lambda m: (m["data"], m["id"]), reverse=True)
        arquivo = DIR_NOTICIAS / mes[:4] / f"{mes}.json"
        alterados += gravar_json(arquivo, lista)
        meses.append({
            "mes": mes,
            "arquivo": arquivo.relative_to(DIR_DADOS).as_posix(),
            "total": len(lista),
            "por_unidade": dict(sorted(Counter(m["unidade"] for m in lista).items())),
        })

    todas = sorted(base.values(), key=lambda m: (m["data"], m["id"]), reverse=True)
    alterados += gravar_json(ARQ_RECENTES, todas[:TOTAL_RECENTES])

    totais = Counter(m["unidade"] for m in base.values())
    indice = {
        "atualizado_em": datetime.now(FUSO_BAHIA).isoformat(timespec="seconds"),
        "coleta_ate": coleta_ate,
        "total": len(base),
        "unidades": [
            {"slug": u.slug, "nome": u.nome, "portal": u.base, "total": totais.get(u.slug, 0),
             "marcas": caminhos_marca(u)}
            for u in UNIDADES
        ],
        "meses": meses,
    }
    gravar_json(ARQ_INDICE, indice)
    return alterados


# ---------------------------------------------------------------- comandos


def baixar_marcas(acesso: Acesso) -> None:
    DIR_MARCAS.mkdir(parents=True, exist_ok=True)
    for unidade in UNIDADES:
        for variante in VARIANTES_MARCA:
            destino = DIR_MARCAS / f"{unidade.slug}-{variante}.png"
            if destino.exists():
                continue
            url = f"{URL_MARCAS}{unidade.prefixo_marca}-{variante}.png"
            if acesso.baixar_arquivo(url, destino):
                print(f"  marca gravada: {destino.relative_to(RAIZ).as_posix()}")
            time.sleep(0.3)


def executar_coleta(modo: str, dry_run: bool) -> int:
    inicio = datetime.now(FUSO_BAHIA)
    base = {} if modo == "completo" else carregar_base()
    desde: str | None = None
    if modo == "incremental":
        if not ARQ_INDICE.exists():
            print("Sem base anterior: rode primeiro --modo completo.")
            return 2
        coleta_ate = datetime.fromisoformat(ler_json(ARQ_INDICE)["coleta_ate"])
        desde = (coleta_ate - FOLGA_INCREMENTAL).strftime("%Y-%m-%dT%H:%M:%S")
        print(f"Coleta incremental: publicado ou alterado desde {desde}")

    falhas: list[str] = []
    novas = Counter[str]()
    with Acesso() as acesso:
        for unidade in UNIDADES:
            antes = len(base)
            try:
                lote = list(coletar_unidade(acesso, unidade, desde))
            except ErroColeta as erro:
                falhas.append(f"{unidade.nome}: {erro}")
                print(f"{unidade.nome:<22} FALHA {erro}")
                continue
            for materia in lote:
                base[materia["id"]] = materia
            novas[unidade.slug] = len(base) - antes
            sem_imagem = sum(1 for m in lote if not m["imagem"])
            print(f"{unidade.nome:<22} {len(lote):>5} recebidas, {novas[unidade.slug]:>5} novas, "
                  f"{sem_imagem:>4} sem imagem")
            time.sleep(PAUSA_S)
        creditos = acesso.creditos_scraper

    replicas = marcar_replicas(base)
    print(f"\nTotal na base: {len(base)} matérias.")
    print(f"Réplicas da Reitoria marcadas: {dict(replicas) or 'nenhuma'}")
    print(f"Créditos do ScraperAPI usados: {creditos}")

    if modo == "completo" and falhas:
        print("Coleta completa com falhas: a base não foi gravada.\n  " + "\n  ".join(falhas))
        return 1
    if dry_run:
        print("Simulação (--dry-run): nada foi gravado.")
        return 0

    alterados = gravar_base(base, inicio.isoformat(timespec="seconds"))
    print(f"Arquivos de dados alterados: {alterados}.")
    for falha in falhas:
        print(f"::warning::Unidade não coletada nesta rodada: {falha}")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Coletor do Jornal Bem Baiano")
    parser.add_argument("--modo", choices=("completo", "incremental"))
    parser.add_argument("--marcas", action="store_true", help="baixa as marcas das unidades")
    parser.add_argument("--dry-run", action="store_true", help="coleta sem gravar")
    args = parser.parse_args()
    if not args.modo and not args.marcas:
        parser.error("informe --modo completo, --modo incremental ou --marcas")

    if args.marcas:
        with Acesso() as acesso:
            baixar_marcas(acesso)
    if args.modo:
        return executar_coleta(args.modo, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
