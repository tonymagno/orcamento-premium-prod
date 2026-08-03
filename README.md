<h1 align="center">Orçamento Premium</h1>

<p align="center">
  <img src="https://img.shields.io/badge/Status-In%20Development-70A5FD?style=for-the-badge" alt="Status">
  <img src="https://img.shields.io/badge/Type-SaaS%20Web%20App-111827?style=for-the-badge" alt="Type">
  <img src="https://img.shields.io/badge/Focus-Productivity%20%26%20Automation-10B981?style=for-the-badge" alt="Focus">
  <img src="https://img.shields.io/badge/Scope-Business%20Oriented-8B5CF6?style=for-the-badge" alt="Scope">
</p>

<p align="center">
  <strong>Plataforma SaaS para criação, organização e gestão inteligente de orçamentos.</strong>
</p>

<p align="center">
  Uma solução pensada para transformar processos manuais em fluxos claros, rápidos e escaláveis.
</p>

---

## Overview

**Orçamento Premium** é um sistema web criado para profissionalizar a forma como orçamentos são montados, gerenciados e acompanhados.

O projeto nasceu para resolver um problema real: muitas empresas ainda dependem de planilhas, mensagens soltas e processos repetitivos para lidar com propostas comerciais. Isso gera perda de tempo, baixa padronização e dificuldade de controle.

Este projeto propõe uma experiência centralizada, moderna e organizada, com foco em produtividade, clareza e crescimento.

---

## Business Problem

Empresas e profissionais autônomos frequentemente enfrentam:

- retrabalho ao montar orçamentos;
- baixa organização de propostas enviadas;
- ausência de histórico centralizado;
- dificuldade para acompanhar status;
- falhas de padronização visual;
- processo comercial lento e manual.

O **Orçamento Premium** foi desenhado para reduzir fricção operacional e criar uma base real para um produto escalável.

---

## Key Goals

- automatizar a criação de orçamentos;
- centralizar dados de clientes e propostas;
- facilitar a gestão de status;
- melhorar a apresentação profissional;
- preparar o projeto para evolução como SaaS;
- reduzir esforço manual e aumentar eficiência.

---

## Core Features

- cadastro e gerenciamento de clientes;
- criação de orçamentos personalizados;
- edição e atualização de propostas;
- controle por status;
- histórico de registros;
- interface responsiva;
- fluxo intuitivo;
- base para autenticação e perfis;
- estrutura pronta para novos módulos;
- possibilidade de exportação e integrações futuras.

---

## Tech Stack

<p align="center">
  <img src="https://skillicons.dev/icons?i=html,css,javascript,react,python,nodejs,postgres,mongodb,git,github,vscode,linux,postman,figma" />
</p>

### Front-end
- HTML5
- CSS3
- JavaScript
- React

### Back-end
- Python
- Node.js
- API REST
- regras de negócio
- autenticação de usuários

### Database
- PostgreSQL
- MongoDB

### Tools
- Git
- GitHub
- VS Code
- Linux
- Postman
- Figma

---

## Architecture Highlights

O projeto foi pensado com foco em:

- separação de responsabilidades;
- legibilidade de código;
- escalabilidade;
- manutenção simplificada;
- evolução por módulos;
- base sólida para produto real.

---

## Screenshots

<p align="center">
  <img src="./assets/screenshots/home.png" alt="Home screen" width="31%">
  <img src="./assets/screenshots/dashboard.png" alt="Dashboard" width="31%">
  <img src="./assets/screenshots/orcamento.png" alt="Quotation screen" width="31%">
</p>

<p align="center">
  <em>Substitua as imagens acima por capturas reais do projeto em execução.</em>
</p>

### Recommended screenshot set
- Landing page / Home
- Dashboard administrativo
- Tela de criação de orçamento
- Lista de propostas
- Detalhe de orçamento
- Tela de login ou cadastro

---

## Project Structure

```bash
orcamento-premium/
├── src/
├── public/
├── assets/
│   └── screenshots/
├── components/
├── pages/
├── services/
├── utils/
├── styles/
├── tests/
├── README.md
└── package.json
```

---

## Deploy e URL pública

O projeto não fica preso a um provedor específico: a URL pública é controlada pela variável de ambiente `APP_URL`.

### URL padrão para testes

Se `APP_URL` não estiver configurada, o app usa o domínio esperado da Vercel:

```text
https://orcamento-premium-prod.vercel.app
```

### Variáveis recomendadas

```bash
APP_URL=https://orcamento-premium-prod.vercel.app
WEBHOOK_URL=https://orcamento-premium-prod.vercel.app/webhook
MP_ACCESS_TOKEN=seu_token_mercado_pago
DATABASE_URL=sua_url_postgres
```

### Observação sobre Vercel

Este repositório agora inclui uma entrada Flask serverless para Vercel em `api/index.py`, com rotas para `/`, `/health`, `/webhook` e `/webhook/mercadopago`. A interface completa ainda é Streamlit, que depende de um processo Python web persistente; por isso, para migrar 100% da UI para Vercel, o caminho recomendado é:

1. manter o banco externo, como PostgreSQL gerenciado;
2. migrar a interface Streamlit para Next.js/React;
3. manter os webhooks e rotas de pagamento nas APIs serverless já preparadas;
4. configurar `APP_URL` e `WEBHOOK_URL` no painel da Vercel com o domínio real do projeto.

Importante: `404 DEPLOYMENT_NOT_FOUND` na Vercel significa que o projeto ainda não foi publicado nesse domínio. Faça o deploy do repositório na Vercel e configure as variáveis acima para colocar o backend online.
