# Claviculario_v3

## 📝 Visão Geral

`Claviculario_v3` é uma aplicação web em Python/Flask para controle de empréstimo de chaves em escolas, empresas ou instituições. Ela oferece:

- cadastro e aprovação de usuários (Admin/Comum)
- empréstimo e devolução de chaves
- histórico de movimentações
- controle de sessões ativas e expiração
- exportação de relatórios em PDF
- painel de administração para gestão de usuários e chaves

## 🚀 Recursos Principais

- **Empréstimo:** retirada com prazo, aviso de atraso, devolução confirmada ou recusada pelo administrador. Só quem retirou a chave (ou um administrador) pode devolvê-la.
- **Chaves:** cadastro, edição, localização no quadro, busca e filtros. Excluir uma chave mantém o histórico.
- **Usuários:** cadastro com aprovação, banimento, senha temporária com troca obrigatória e controle de dispositivos conectados.
- **Relatórios:** histórico por período e exportação em PDF, no fuso configurado.

## 🐳 Subir o protótipo (Docker)

```bash
cp .env.example .env
# preencha SECRET_KEY e POSTGRES_PASSWORD no .env; gere cada uma com:
openssl rand -hex 32

docker compose up --build -d
docker compose exec app flask criar-admin
```

Acesse `http://localhost:8000`. As migrações rodam sozinhas ao iniciar. Não há usuário nem senha padrão.

Backup e restauração:

```bash
docker compose exec -T db pg_dump -U claviculario claviculario > backup.sql
docker compose exec -T db psql -U claviculario claviculario < backup.sql   # em um banco vazio
```

Para expor fora da rede local, coloque um proxy reverso com HTTPS à frente e defina `SESSION_COOKIE_SECURE=1` e `TRUSTED_PROXIES=1`.

## 💻 Desenvolvimento local

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # defina FLASK_DEBUG=1

flask --app run db upgrade
flask --app run popular-demo       # mostra as senhas geradas no terminal
python run.py
```

Todas as variáveis estão descritas em `.env.example`. Sem `SECRET_KEY` e sem `FLASK_DEBUG=1`, a aplicação não sobe.

## 🔄 Atualizar uma instalação existente

Faça uma cópia do arquivo do banco antes.

- **Banco v3 criado pelo antigo `/setup`:** marque o esquema atual e aplique o restante.
  ```bash
  flask --app run db stamp 0001
  flask --app run db upgrade
  ```
  Se as contas `admin@escola.com` e `joao@escola.com` existirem, troque as senhas ou bana as contas: elas eram públicas.
- **Banco do MVP (`instance/banco.db`):** com o banco novo vazio, rode `flask --app run db upgrade` e `python migrate.py`.

## 📁 Estrutura

- `app/chaves/servico.py`: regras de retirada e devolução
- `app/chaves/`, `app/auth/`, `app/admin/`: rotas
- `app/utils/`: validações, fuso horário e PDF
- `app/cli.py`: comandos `criar-admin` e `popular-demo`
- `migrations/`: versões do banco (Alembic)

## 🧪 Testes e Lint

```bash
pytest -q
ruff check .
```

Os testes de PostgreSQL, incluindo o de retiradas simultâneas, só rodam com `TEST_POSTGRES_URL` definida. Use um banco descartável, porque eles apagam as tabelas. No CI eles rodam sempre.

## 🛑 Problemas Comuns

- **O login volta para a tela de login:** `SESSION_COOKIE_SECURE=1` com acesso por HTTP.
- **`table usuario already exists` ao migrar:** o banco foi criado pelo antigo `/setup`; veja "Atualizar uma instalação existente".
- **Tela sem estilo:** os navegadores precisam de internet, porque Bootstrap, ícones e fontes vêm de CDN.

## 📄 Licença e Contato

- Projeto educativo/sem licença definida (insira `LICENSE` se quiser)
- Mantido por: Alexandre Sampaio Rodrigues

---
