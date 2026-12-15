# Jornal Bem Baiano

O **Jornal Bem Baiano** é um agregador institucional projetado para centralizar e exibir as notícias oficiais da Reitoria e de todos os campi do Instituto Federal Baiano.

## 🚀 Arquitetura e Tecnologias
O projeto é construído focado em máxima performance e pureza de código (Vanilla), eliminando frameworks pesados e dependências externas complexas.

*   **Frontend**: HTML5 Semântico, CSS3 Moderno (CSS Variables, Grid, Flexbox) e JavaScript ES6+.
*   **Design System**: Construído rigorosamente sobre o Manual da Marca do IF Baiano (2015), adotando o tom verde primário (`#2F9E41`) e vermelho secundário (`#CD191E`).
*   **Acessibilidade (A11y)**: Menu de controle para alteração de tamanho de fonte e alternância para o modo Alto Contraste.
*   **Segurança e Privacidade**: Banner integrado para consentimento de cookies em conformidade com a Lei Geral de Proteção de Dados Pessoais (LGPD).
*   **Backend / Automação**: o script `coletor_bem_baiano.py` lê a API REST do WordPress de cada portal e grava os dados em JSON. Roda duas vezes por dia no **GitHub Actions** (00h17 e 06h47 em Salvador).

## 📁 Estrutura do Projeto
- `index.html`: Página principal com o *grid* de notícias.
- `app.js`: lê os arquivos JSON de `data/` e monta a página.
- `style.css`: Folhas de estilo da aplicação e controles do Design System e A11y.
- `404.html`: Tratamento de rotas cegas.
- `coletor_bem_baiano.py`: Motor de varredura Python (Scraper de APIs).
- `.github/workflows/atualizar_noticias.yml`: Automação da execução em nuvem.

---

## 📜 Log de Atualizações (Changelog)

### [15/12/2026] - Agendamento em dobro e imagens que faltavam
*   **Alterado**: a coleta roda às 00h17 e às 06h47 de Salvador. O GitHub atrasa ou pula execuções agendadas, e a segunda cobre o dia se a primeira falhar.
*   **Corrigido**: quando a API do portal nega acesso à imagem destacada, o coletor lê a imagem na página da matéria. O problema atingia 42 matérias, 31 da Reitoria. As já gravadas são corrigidas com uma rodada manual no modo completo.
*   **Alterado**: subtítulo do cabeçalho em todas as páginas: "O que acontece no IF Baiano, tudo num só lugar!"
*   **Removido**: os CSV antigos (`data/campi/`, `data/geral_recentes.csv` e `data/historico_noticias.csv`), que o site não lia mais.

### [14/12/2026] - Motor novo e histórico completo
*   **Alterado**: `coletor_bem_baiano.py` reescrito sem pandas. Modo `--modo completo` (histórico inteiro de cada unidade, da matéria mais antiga à mais recente) e `--modo incremental` (publicado ou alterado desde a última coleta, com 2 dias de folga). `--dry-run` coleta sem gravar.
*   **Adicionado**: base em JSON dividida por mês (`data/noticias/AAAA/AAAA-MM.json`), com `data/indice.json` (meses, totais por unidade, marcas) e `data/recentes.json` (300 mais recentes). Base inicial com 8.601 matérias de 15 unidades.
*   **Adicionado**: imagem destacada de cada matéria (tamanho `medium_large`); sem ela, o site usa a marca da unidade, baixada da sala de imprensa para `assets/marcas/` (60 arquivos).
*   **Adicionado**: marcação de réplicas (`replica_de`): matéria de unidade que repete uma da Reitoria, por semelhança de título e de texto e proximidade de data. 188 réplicas na base inicial.
*   **Corrigido**: endereço do portal de Xique-Xique (`/xique-xique`).
*   **Alterado**: workflow roda todo dia à meia-noite de Salvador, grava toda a pasta `data/` e aceita rodada manual completa. `SCRAPER_API_KEY` é opcional e só é usada se o portal bloquear o acesso direto.
*   **Alterado**: front no sistema visual IF Baiano (redesenho de 04/12/2026: tokens, Rawline e Open Sans, camada Gov.br) e `app.js` reescrito para ler `indice.json`, `recentes.json` e os meses sob demanda (botão "Carregar mais matérias").
*   **Adicionado**: o jornal é um índice. Cada matéria mostra título, resumo e imagem e leva ao portal de origem com "Leia a matéria completa no portal do Campus ..."; o texto completo não é copiado. Réplicas da Reitoria aparecem uma vez, com "Também publicada por".
*   **Adicionado**: sem imagem destacada, ou se ela falhar, entra a marca horizontal da unidade: colorida no fundo claro (texto 17,1:1, símbolo 3,7:1) e branca no alto contraste (17,4:1).
*   **Acessibilidade**: aviso de "abre em nova aba" nos links externos, estado da lista anunciado em região própria (a grade não é mais relida a cada tecla), estado de carregamento, busca com espera de 250 ms, filtros na URL, estilos de `:active` e `:disabled`, mensagem na página no lugar do `alert()`.
*   **Observação**: os CSV antigos em `data/` não são mais lidos e podem ser removidos num próximo commit.

### [23/07/2026] - Lançamento da Arquitetura Base 
*   **Adicionado**: Implementação do script robô coletor de dados (`coletor_bem_baiano.py`) integrado ao endpoint `_embed` da API do WordPress Institucional para capturar miniaturas, datas, resumos e links dos 15 campi do IF Baiano (6.585 matérias).
*   **Adicionado**: Construção da interface *Vanilla* com `index.html`, `style.css` (Cores IF Baiano 2015 implementadas), `404.html` e motor lógico de carregamento assíncrono via `app.js`.
*   **Adicionado**: Recursos nativos de acessibilidade (A11y) e política de cookies (LGPD).
*   **Adicionado**: Criação do arquivo de automação `.github/workflows/atualizar_noticias.yml` projetado para rodar a cada 12h garantindo a atualização do banco de dados de notícias sem intervenção manual.
