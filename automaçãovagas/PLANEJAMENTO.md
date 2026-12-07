# Automação de captação de vagas — Planejamento

## Objetivo
Buscar periodicamente vagas em vários sites a partir de palavras-chave configuráveis,
guardar tudo num banco SQLite sem duplicar e exibir num dashboard web com filtros,
links e detalhes de cada vaga.

## Requisitos definidos
| Item | Decisão |
|---|---|
| Sites | Gupy, Nerdin, Programathor, LinkedIn, Catho, InfoJobs, Remotive, Indeed |
| Filtro | Tipos de vaga (programador, analista, gestor, consultor de TI) × níveis (júnior, pleno) em `config.yaml`, + termos avulsos, exclusão, modalidade, idade máxima |
| Saída | PostgreSQL no Docker + dashboard web local (páginas Painel e Aplicadas) |
| Execução | `Iniciar Vagas.exe` (Docker Compose) + coleta pelo painel ou Agendador de Tarefas |

## Como cada site entrega as vagas (investigado em 03/12/2026)
| Site | Método | Busca por termo | Paginação | Situação |
|---|---|---|---|---|
| Gupy | JSON `portal.gupy.io/api/job-search/jobs` | `jobName=` | `limit`/`offset` | OK |
| Nerdin | HTML (`div.vaga-card`) | `vagas.php?busca=` | `pagina=` | OK |
| Programathor | HTML (`div.cell-list`) | não tem busca livre: lista geral + filtro local | `page=` | OK |
| LinkedIn | HTML da listagem pública (`jobs-guest`) | `keywords=` + `geoId` | `start=` (+25) | OK, mas limita (HTTP 429) |
| Catho | HTML (`li[data-offer-item]`) | slug na URL `/vagas/<termo>/` | `page=` | OK |
| InfoJobs | HTML (`div.js_rowCard`) | `empregos.aspx?palabra=` | `page=` | OK |
| Remotive | API JSON pública | `search=` | não pagina | OK (só remoto/internacional) |
| Indeed | HTML | `q=` | `start=` | **Bloqueado (HTTP 403 anti-bot)**: desativado |

### Cuidados
- **LinkedIn** proíbe coleta automatizada nos termos de uso e devolve 429 quando pede rápido demais.
  O coletor usa só a listagem pública, poucas páginas e intervalos maiores. Use por sua conta e risco.
- **Indeed** bloqueia clientes automatizados. O projeto não contorna proteções anti-bot. O coletor só
  tenta uma requisição normal e registra o bloqueio. Alternativa: receber os alertas de vaga do Indeed
  por e-mail e importar.
- **Remotive** permite usar a API, mas pede para não republicar as vagas em outros sites e para
  manter o link de volta. Uso pessoal no dashboard é ok.
- Respeito ao `robots.txt` (as URLs usadas são permitidas), intervalo entre requisições e
  identificação por User-Agent comum.

## Arquitetura
```
config.yaml ──► python -m vagas coletar  (ou botão "Coletar agora" no painel)
                   │
                   ├─► coleta.py             (categorias × níveis -> termos; uma thread por site)
                   ├─► coletores/<site>.py   (um por site, mesma interface)
                   │      └─ http.py (retry, atraso, decodificação)
                   ├─► classificacao.py      (tipo de vaga e nível pelo título)
                   ├─► filtros.py            (exclusões, modalidade, idade, nível, categoria)
                   └─► db.py                 (PostgreSQL/SQLite: upsert sem duplicar, execuções, candidaturas)

python -m vagas dashboard ─► dashboard/app.py (Flask + waitress) ─► templates/index.html, aplicadas.html
```

- Cada coletor implementa `buscar(termo) -> Iterable[Vaga]`. Adicionar site novo = criar um arquivo
  e registrar em `coletores/__init__.py`.
- Deduplicação por `(fonte, id_externo)`; reaparecer atualiza `visto_em`.
- Cada execução grava em `execucoes` quantas vagas veio e quantas eram novas, por site, com erro se houver.
  Um site quebrado não para os outros.

### Banco (PostgreSQL do Docker; SQLite opcional)
- `vagas`: fonte, id_externo, titulo, empresa, local, modalidade, salario, nivel, contrato, tags,
  descricao, url, publicada_em, coletada_em, visto_em, termo, status
  (`nova`, `interesse`, `aplicada`, `descartada`), categoria, senioridade, busca
- `execucoes`: inicio, fim, fonte, termo, encontradas, novas, erro
- `candidaturas`: vaga_id (vazio = registrada à mão), título, empresa, local, modalidade, salário,
  url, fonte, aplicada_em, etapa, observacoes
- `meta`: assinatura da configuração de classificação (muda -> reclassifica tudo)

### Dashboard
- Indicadores: total, novas nas últimas 24 h, por fonte, última execução.
- Tabela com busca, filtros (fonte, modalidade, status, período), link para a vaga e detalhes expansíveis.
- Botões para marcar status (interesse / aplicada / descartada).

## Etapas
1. Núcleo: config, modelo, banco, cliente HTTP, filtros.
2. Coletores dos 8 sites.
3. CLI (`coletar`, `dashboard`, `testar <site>`).
4. Dashboard Flask.
5. Script de agendamento no Windows.
6. Teste real de coleta e ajuste dos parsers.

## Ampliação (07/12/2026)
- **Tipos de vaga e níveis.** A busca deixou de ser uma lista solta de termos: cada categoria
  (`config.yaml > categorias`) tem termos de busca, e cada termo é combinado com cada nível
  ("analista de sistemas pleno"). Testado em Gupy, Nerdin, Catho e InfoJobs: a busca com o nível
  no termo traz resultados bem mais relevantes que buscar só o cargo.
- **Classificação pelo título** (`classificacao.py`): categoria = cargo que aparece primeiro no
  título; analista/gestor/consultor só contam com palavra de TI no título (os sites devolvem
  "Analista Financeiro", "Gestão Financeira" para buscas de TI). Nível por Jr/Pl/Sr/I/II/III no
  título ou no campo de nível do site, nunca pela descrição ("pleno domínio").
  Vaga achada por termo de categoria só entra se for de uma das categorias escolhidas.
- **Coleta em paralelo**: uma thread por site (cada uma com seu cliente HTTP e conexão), o que
  reduz a coleta padrão (36 buscas por site) de ~10 para ~3 minutos. Progresso por site no painel.
- **PostgreSQL no Docker** (`docker-compose.yml`, porta 5435 só em 127.0.0.1) no lugar do SQLite;
  o `db.py` aceita os dois (mesmo SQL, placeholders `?`, datas em texto). Dados antigos copiados
  com `python -m vagas importar data/vagas.db`.
- **Candidaturas**: tabela `candidaturas` com cópia dos dados da vaga (fica salva mesmo se o site
  tirar a vaga do ar), etapa, data e anotações; também aceita candidaturas feitas fora do painel.
  Marcar "Aplicada" cria a candidatura; tirar o status apaga.
- **Lançador**: `Iniciar Vagas.exe` / `Parar Vagas.exe`, compilados de um C# pequeno com o csc do
  .NET Framework que vem no Windows (sem dependências).

## Evoluções futuras
- Notificação (Telegram/e-mail) de vagas novas que batem com os termos.
- Pontuação de aderência da vaga ao perfil (ex.: usando um LLM).
- Mais sites (Vagas.com, Trampos, Glassdoor, sites de carreira de empresas específicas).
- Rodar num servidor/nuvem para não depender do PC ligado.
