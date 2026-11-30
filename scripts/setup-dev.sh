#!/usr/bin/env bash
# Prepara o ambiente: credenciais aleatórias, dependências, navegador do robô e e-mail de teste.
set -euo pipefail
cd "$(dirname "$0")/.."

# 1. Credenciais do portal, aleatórias e só no .env (fora do Git)
# (se um .env ficou incompleto por erro numa execução anterior, é refeito)
if [[ ! -f .env ]] || grep -q '^PORTAL_SENHA=$' .env; then
  cp .env.example .env
  # Python já está no ambiente; o openssl nem sempre (a imagem do Codespace não traz).
  senha="Rh$(python3 -c 'import secrets; print(secrets.token_urlsafe(12).replace("-", "x").replace("_", "y"))')1"
  segredo="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  sed -i "s/^PORTAL_SENHA=.*/PORTAL_SENHA=${senha}/; s/^PORTAL_SEGREDO_SESSAO=.*/PORTAL_SEGREDO_SESSAO=${segredo}/" .env
  echo "✓ Credenciais do portal geradas em .env"
fi

# 1b. Segredo que protege o estado do robô (acrescentado em .env antigos, sem mexer no resto)
if ! grep -q '^ROBO_SEGREDO_ESTADO=.\+' .env; then
  sed -i '/^ROBO_SEGREDO_ESTADO=/d' .env
  echo "ROBO_SEGREDO_ESTADO=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" >> .env
  echo "✓ Segredo do estado do robô gerado em .env"
fi

# 2. Ambiente virtual (.venv): isola as dependências do projeto do Python do sistema,
#    que em distribuições recentes é protegido contra instalações globais (PEP 668).
# (refaz o .venv se ele existir sem o pip, o que acontece quando o python3-venv falta)
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -m pip --version > /dev/null 2>&1; then
  if ! python3 -m venv --clear .venv > /dev/null 2>&1; then
    echo "→ Instalando o suporte a ambientes virtuais do Python..."
    sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv > /dev/null
    python3 -m venv --clear .venv
  fi
fi
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements-dev.txt
.venv/bin/python -m playwright install --with-deps chromium > /dev/null
echo "✓ Ambiente virtual, dependências e Chromium instalados"


# 3. Servidor de e-mail de teste
docker compose up -d mailpit
echo "✓ Mailpit em http://localhost:8025"

# 4. Planilha de admissões fictícia
.venv/bin/python -m dados.gerar_planilha

echo ""
echo "Pronto. Ative o ambiente virtual nos terminais novos com: source .venv/bin/activate"
