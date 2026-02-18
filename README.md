# CLAUDEZAI WEB

Interface web que fornece terminal interativo no browser para ferramentas de IA de codificacao.

## Ferramentas Suportadas

- **Claude Code** (Anthropic) - Terminal completo via PTY
- **Qwen Code** (Alibaba) - Terminal completo via PTY
- **Kimi Code** (Moonshot AI) - Terminal completo via PTY
- **Codex** (OpenAI) - Terminal completo via PTY

## Arquitetura

Browser (xterm.js) <--WebSocket--> FastAPI (Python) <--PTY--> CLI Tool

### Backend
- **FastAPI** com WebSocket para comunicacao bidirecional em tempo real
- **PTY (pseudo-terminal)** para cada sessao, fornecendo experiencia identica ao terminal nativo
- Dados binarios (ANSI escape codes, cores) transmitidos diretamente via WebSocket

### Frontend
- **xterm.js** v5.3.0 para emulacao de terminal no browser
- Tela de selecao de ferramenta antes de iniciar o terminal
- Responsivo para mobile e desktop
- Persistencia de sessao via sessionStorage

## Pre-requisitos

- Python 3.10+
- Node.js 18+ (para ferramentas CLI)
- nginx (para reverse proxy)

## Instalacao

1. Clone o repositorio:
   git clone https://github.com/RONALDBUZAGLO/claudezai-web.git /opt/claudezai-web

2. Instale as dependencias Python:
   pip install -r backend/requirements.txt

3. Configure o .env:
   cp .env.example .env
   Edite .env com suas chaves

4. Inicie o servidor:
   ./run.sh

## Configuracao Nginx

Adicione ao seu site nginx:

    map $http_upgrade $connection_upgrade {
        default upgrade;
        ''      close;
    }

    location = /claude { return 301 /claude/; }
    location /claude/ {
        proxy_pass http://127.0.0.1:8081/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_read_timeout 86400;
        proxy_send_timeout 86400;
    }

## Desenvolvimento

Consulte WORKFLOW.md em /root/projetos/ para o fluxo de trabalho com branches e PRs.

## Licenca

MIT
