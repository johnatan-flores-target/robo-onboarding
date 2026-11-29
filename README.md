# 🤖 Robô de Onboarding: RPA para admissão de funcionários

[![CI](https://github.com/johnatantech/robo-onboarding/actions/workflows/ci.yml/badge.svg)](https://github.com/johnatantech/robo-onboarding/actions/workflows/ci.yml)

Robô de **RPA em Python** que automatiza a admissão de novos funcionários a partir de uma planilha
do RH: cria a conta no portal corporativo **pela interface**, gera o contrato em Word, agenda o
primeiro dia e envia o e-mail de boas-vindas. Projeto de portfólio com foco em **robustez**:
retomada do ponto em que parou, sem duplicidade, novas tentativas em falhas passageiras e
relatório final.

> Todos os sistemas e dados são fictícios e fazem parte do próprio projeto. Nenhum sistema de
> terceiros é automatizado e nada é enviado para fora do ambiente.

## O processo automatizado
Para cada linha da planilha de admissões:

1. **Valida** os dados (CPF, e-mails, data de início futura). Linhas com problema vão para o
   relatório, sem travar as demais.
2. **Cria a conta** no Portal de Identidade, preenchendo o formulário como uma pessoa faria.
3. **Gera o contrato** em Word a partir de um modelo.
4. **Agenda o primeiro dia** com convite de calendário para o funcionário e o gestor.
5. **Envia dois e-mails**: boas-vindas (contrato e convite anexos, gestor em cópia) e, separado,
   as credenciais (login e senha temporária, só para o funcionário).
6. **Registra o resultado** de cada etapa e gera um relatório em Excel.

## Os sistemas simulados
| Sistema | O que é | Onde |
|---------|---------|------|
| Portal de Identidade | Sistema web **sem API** (como muitos legados), com login, CSRF e senha temporária exibida uma única vez | `portal/`, porta 8000 |
| Caixa de e-mail de teste | [Mailpit](https://mailpit.axllent.org): captura os e-mails enviados e mostra no navegador | porta 8025 |
| Planilha de admissões | Pessoas fictícias geradas com Faker (CPFs válidos), com 4 linhas problemáticas de propósito | `dados/` |

O portal pode simular **instabilidade** (`PORTAL_FALHA_PERCENTUAL`) e **lentidão**
(`PORTAL_LENTIDAO_MS`), para demonstrar como o robô se recupera de falhas reais.

## Stack
| Camada | Tecnologia |
|--------|-----------|
| Robô | Python 3.12, Playwright |
| Documentos | python-docx (contrato), openpyxl (planilhas), icalendar (convites) |
| Portal simulado | FastAPI, Jinja2, SQLite |
| Testes | pytest |
| Ambiente | GitHub Codespaces / Dev Containers, Docker Compose |
| CI | GitHub Actions |

## Como rodar
O jeito mais simples é abrir no **GitHub Codespaces**: o ambiente se configura sozinho (dependências,
navegador do robô, servidor de e-mail, credenciais aleatórias e planilha fictícia).

```bash
bash scripts/subir-portal.sh        # Portal de Identidade em http://localhost:8000
python -m robo                      # em outro terminal: roda o robô sobre dados/admissoes.xlsx
python -m pytest                    # testes (inclui ponta a ponta com navegador real)
```

Ao final, o robô mostra um resumo por linha (concluída, rejeitada na validação ou com falha, e em
qual etapa). Os contratos ficam em `saida/contratos/`, os prints de falhas em `saida/erros/`, o log
em `saida/robo.log`, e os e-mails aparecem na caixa do Mailpit (porta 8025).

As credenciais do portal ficam no arquivo `.env` (gerado pelo `scripts/setup-dev.sh`, fora do Git).

## Decisões técnicas
- **Verificação prévia antes de agir**: o robô confere se o portal e o servidor de e-mail respondem
  antes de criar qualquer conta. Como a senha temporária só aparece uma vez, criar a conta e
  descobrir depois que o e-mail está fora do ar significaria perder as credenciais.
- **Consulta antes de criar**: cada CPF é buscado no portal antes do cadastro; rodar o robô de novo
  reaproveita a conta existente em vez de duplicar.
- **Uma linha com problema não derruba as outras**: validação, falha no portal ou no e-mail são
  registradas com a etapa e um print da tela, e o robô segue.
- **Credenciais em e-mail separado** e senha **nunca** em logs, relatórios ou contratos (a classe
  `Conta` esconde a senha até na representação em texto).
- **E-mails fictícios em `example.com`**, domínio reservado (RFC 2606) que nunca entrega mensagens:
  mesmo apontado por engano para um servidor real, o robô não alcança pessoas de verdade.
- **Convite com identificador estável**: rodar o robô de novo atualiza o mesmo evento na agenda.
- **Portal sem API de propósito**: o robô opera a interface, localizando campos pelos rótulos que
  uma pessoa vê, o que torna a automação resistente a mudanças internas do HTML.
- **Segurança mesmo no sistema simulado**: senhas com PBKDF2 e sal aleatório, comparação em tempo
  constante, proteção CSRF nos formulários e credenciais fora do código.
- **Dados pessoais protegidos**: CPF mascarado em logs e relatórios (`***.982.247-**`).
- **Versões fixas e com pelo menos 14 dias de publicação, inclusive das dependências indiretas**
  (`constraints.txt`). A regra nasceu de um caso real: o `lxml` 6.2.1 saiu no mesmo dia sem pacote
  pronto e quebrava a instalação.
- **Ambiente virtual (`.venv`)** em vez do Python do sistema, que em distribuições recentes é
  protegido contra instalações globais (PEP 668).

## Roadmap
| Fase | Entrega | Status |
|------|---------|--------|
| 1 | Fundação: portal simulado, e-mail de teste, planilha fictícia, validações | ✅ |
| 2 | As etapas do robô (conta, contrato, agenda, e-mail), com verificação prévia | ✅ |
| 3 | Orquestração: estado, retomada, novas tentativas, tratamento de falhas | ⏳ |
| 4 | Relatório final e painel de acompanhamento | ⏳ |
| 5 | Testes de ponta a ponta, README final e demonstração em vídeo | ⏳ |

## Aprendizados do caminho
- **Codespace em modo de recuperação**: sem pip, sem openssl e com pacotes incompatíveis, a causa era
  uma só: a construção do ambiente falhou e o GitHub abriu um contêiner Alpine de recuperação
  (pista: o caminho `linux-alpine` no terminal). A imagem foi trocada por Ubuntu 24.04.

## Autor
**Johnatan Flores**

- GitHub: [@johnatantech](https://github.com/johnatantech)
- Portfólio: [johnatantech.github.io](https://johnatantech.github.io)
