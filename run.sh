#!/bin/bash
# CLAUDEZAI WEB - Script de inicialização

cd /opt/claudezai-web

# Ativa venv existente
source /opt/whatsapp-ai-messenger/venv/bin/activate

# Inicia servidor
echo "🚀 Iniciando CLAUDEZAI WEB..."
echo "📍 Acesse: http://localhost:8081"
echo "📱 Na rede: http://$(hostname -I | awk '{print $1}'):8081"
echo ""

python -m uvicorn backend.main:app --host 0.0.0.0 --port 8081
