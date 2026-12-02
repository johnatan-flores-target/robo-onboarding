# 🤖 Robô de Onboarding: RPA para admissão de funcionários

[![CI](https://github.com/johnatan-flores/robo-onboarding/actions/workflows/ci.yml/badge.svg)](https://github.com/johnatan-flores/robo-onboarding/actions/workflows/ci.yml)

**Um robô de RPA em Python que transforma a planilha de admissões do RH em contas criadas,
contratos gerados, convites agendados e e-mails de boas-vindas enviados, sem duplicar nada,
sem perder senhas e sabendo se recuperar de falhas.**

![O robô preenchendo o portal corporativo sozinho](docs/imagens/robo-em-acao.gif)

*O robô entrando no portal e cadastrando as admissões campo a campo, como uma pessoa faria.*

> Todos os sistemas e dados são fictícios e fazem parte do próprio projeto. Nenhum sistema de
> terceiros é automatizado e nada é enviado para fora do ambiente.

## Em 30 segundos
- **Automatiza pela interface** um portal corporativo **sem API** (como muitos sistemas legados),
  localizando os campos pelos rótulos que uma pessoa vê.
- **À prova de falhas:** novas tentativas com espera crescente, retomada do ponto em que parou,
  zero duplicidade e recuperação de credenciais perdidas.
- **Pensado para quem opera:** relatório em Excel que diz *o que fazer* em cada problema e um
  painel web de acompanhamento.
- **Segurança e LGPD desde o início:** CPF mascarado em logs e relatórios, senha nunca gravada,
  estado protegido por HMAC e dependências fixadas.
- **70 testes automatizados**, incluindo cenários de ponta a ponta com navegador real: portal
  instável, Ctrl+C no meio da execução, e-mail fora do ar e conta criada por fora do robô.

## O processo automatizado
Para cada linha da planilha de admissões, o robô:

1. **Valida** os dados (CPF com dígitos verificadores, e-mails, data de início futura, CPF repetido).
2. **Consulta o CPF no portal** e só então **cria a conta**, capturando a senha temporária no
   único momento em que ela aparece.
3. **Gera o contrato** em Word.
4. **Cria o convite** do primeiro dia (`.ics`, aceito por Outlook e Gmail).
5. **Envia dois e-mails**: boas-vindas (contrato e convite anexos, gestor em cópia) e, separado,
   as credenciais (só para o funcionário).
6. **Registra tudo** no estado, gera o relatório e atualiza o painel.

## Robustez: o que separa este robô de um script
| Situação | O que o robô faz |
|----------|-----------------|
| Portal instável (erro 503, lentidão) | Novas tentativas com espera crescente (1s, 2s, 4s...) e variação aleatória |
| Robô interrompido (Ctrl+C, queda) | Estado gravado a cada etapa; a próxima execução continua de onde parou |
| Rodar duas vezes | Nada se repete: nem conta, nem contrato, nem e-mail |
| Conta criada, mas a senha nunca chegou | Gera uma nova senha temporária pelo portal e entrega |
| Conta que já existia antes do robô | Não altera a senha: marca a linha como **atenção** para a TI verificar |
| E-mail fora do ar antes de começar | Verificação prévia: não cria nenhuma conta |
| Dado inválido na planilha | Rejeita a linha com o motivo e segue com as demais |

## O que o RH recebe
**Painel de acompanhamento** (somente leitura, atualiza sozinho a cada 10 segundos): situação de
cada admissão com o horário de cada etapa e o histórico de execuções.

![Painel com a situação de cada admissão e o histórico de execuções](docs/imagens/painel.png)

**Detalhe de cada execução, com a orientação do que fazer** em cada linha que precisa de atenção:

![Detalhe de uma execução no painel, com a coluna "O que fazer"](docs/imagens/painel-execucao.png)

**Relatório em Excel** a cada execução, com três abas (Resumo, Detalhe e Ação necessária), pronto
para encaminhar ou imprimir. Sai até de execuções interrompidas, marcado como tal.

<img src="docs/imagens/relatorio-resumo.png" alt="Aba de resumo do relatório, com totais e gráfico" width="420">

**E o funcionário recebe** as boas-vindas com contrato e convite anexos (a senha chega em um
e-mail separado):

<img src="docs/imagens/email-boas-vindas.png" alt="E-mail de boas-vindas com contrato e convite anexos" width="620">

## Os sistemas simulados
| Sistema | O que é |
|---------|---------|
| **Portal de Identidade** (`portal/`) | Sistema web sem API, com login, proteção CSRF, senhas com hash e **senha temporária exibida uma única vez**. Simula instabilidade e lentidão por configuração. |
| **Caixa de e-mail de teste** | [Mailpit](https://mailpit.axllent.org): captura os e-mails e mostra no navegador (porta 8025). |
| **Planilha de admissões** (`dados/`) | Pessoas fictícias com CPFs válidos e e-mails em `example.com`, mais 4 linhas com problemas de propósito. |

<img src="docs/imagens/portal-conta-criada.png" alt="Portal de Identidade exibindo a senha temporária da conta recém-criada" width="620">

## Como rodar
O jeito mais simples é abrir no **GitHub Codespaces**: o ambiente se configura sozinho
(dependências, navegador do robô, servidor de e-mail, credenciais aleatórias e planilha fictícia).

```bash
bash scripts/subir-portal.sh        # Portal de Identidade em http://localhost:8000
python -m robo.painel               # painel em http://localhost:8001 (outro terminal)
python -m robo                      # o robô, sobre dados/admissoes.xlsx (outro terminal)
python -m pytest                    # os 70 testes
```

Opções do robô: `--zerar-estado` (começa do zero), `--gravar-video` (grava a sessão do navegador
em `saida/videos`, para auditoria) e `--visivel` (mostra o navegador, em máquina com tela).

Os resultados ficam em `saida/`: relatórios, contratos, prints de falhas, vídeos e o log.

## Stack
| Camada | Tecnologia |
|--------|-----------|
| Robô | Python 3.12, Playwright |
| Documentos | python-docx (contrato), openpyxl (planilhas e relatório), icalendar (convites) |
| Portal simulado e painel | FastAPI, Jinja2, SQLite |
| Testes | pytest, com testes de ponta a ponta em navegador real |
| Ambiente | GitHub Codespaces / Dev Containers (Ubuntu 24.04), Docker Compose |
| CI | GitHub Actions |

## Decisões técnicas
**Segurança e proteção de dados**
- **Senha nunca gravada**: nem no estado, nem em logs, relatórios ou contratos. A classe `Conta`
  esconde a senha até na representação em texto, para ela não vazar num log por acidente.
- **Credenciais em e-mail separado** das boas-vindas, que vão com o gestor em cópia.
- **Estado sem CPF**: cada registro é identificado por um HMAC-SHA256 do CPF com um segredo do
  `.env`. Um hash comum não bastaria: com só 9 dígitos livres, daria para descobrir o CPF testando todos.
- **CPF mascarado** (`***.982.247-**`) em logs, relatórios e no painel.
- **E-mails fictícios em `example.com`**, domínio reservado (RFC 2606) que nunca entrega mensagens.
- **Painel que não confia no próprio banco**: só entrega arquivos de dentro de `saida/relatorios/`.
- **Versões fixas e com pelo menos 14 dias de publicação, inclusive das dependências indiretas**
  (`constraints.txt`). A regra nasceu de um caso real: o `lxml` 6.2.1 saiu no mesmo dia sem pacote
  pronto e quebrava a instalação.

**Engenharia do robô**
- **Verificação prévia**: confere portal e e-mail antes de criar qualquer conta, porque a senha
  temporária só aparece uma vez.
- **"Criando conta" gravado antes do cadastro**: se o robô cair entre o envio do formulário e a
  gravação do resultado, a próxima execução ainda sabe que a conta foi criada por ele.
- **Convite com identificador estável**: rodar de novo atualiza o mesmo evento na agenda.
- **Testes de instabilidade reproduzíveis**: a falha simulada aceita uma semente
  (`PORTAL_FALHA_SEMENTE`), então o teste com 40% de falhas dá sempre o mesmo resultado.
- **Migração automática do estado**: versões novas acrescentam colunas a estados antigos sem perder dados.
- **Horários no fuso de Brasília** no relatório e no painel, mesmo com o servidor em UTC.
- **Limite conhecido**: se o robô cair exatamente entre o servidor aceitar um e-mail e o estado ser
  gravado, esse e-mail pode sair de novo na retomada (entrega "pelo menos uma vez"). Garantir
  "exatamente uma vez" exigiria apoio do próprio servidor de e-mail.

## Aprendizados do caminho
- **Testar de verdade revela o que o teste unitário não pega.** Rodar o robô com o portal e o
  e-mail reais mostrou que ele criava contas antes de saber se conseguiria enviar as credenciais,
  o que deu origem à verificação prévia.
- **Codespace em modo de recuperação**: sem pip, sem openssl e com pacotes incompatíveis, a causa
  era uma só: a construção do ambiente falhou e o GitHub abriu um contêiner Alpine de recuperação
  (pista: o caminho `linux-alpine` no terminal).
- **Python do sistema protegido (PEP 668)**: a resposta foi um ambiente virtual, que é a boa
  prática de qualquer forma.
- **Ligar um controle novo sobre dados antigos tem efeito colateral**: ao passar a guardar estado,
  o robô não reconhecia as contas criadas antes, e corretamente se recusou a alterar as senhas delas.

## Estrutura
```
robo/            o robô: portal, contrato, agenda, e-mails, estado, tentativas, relatório
robo/painel/     painel web de acompanhamento (somente leitura)
portal/          Portal de Identidade simulado (o sistema que o robô opera)
dados/           gerador da planilha fictícia
tests/           70 testes, incluindo ponta a ponta com navegador real
scripts/         preparação do ambiente e subida do portal
docs/imagens/    capturas e o GIF deste README
```

## Autor
**Johnatan Flores**

- GitHub: [@johnatan-flores](https://github.com/johnatan-flores)
- Portfólio: [johnatan-flores.github.io](https://johnatan-flores.github.io)
