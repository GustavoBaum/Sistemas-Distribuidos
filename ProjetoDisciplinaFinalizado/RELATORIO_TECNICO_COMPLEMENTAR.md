# Relatório técnico complementar — S3, Excel, e-mails e descontos por quantidade

## 1. Ponto de partida

O `Projeto_Aprimorado` já orquestra no Mule ESB 3.9 (`integracao/integracao/src/main/app/integracao.xml`) as etapas abaixo, no fluxo `processarPedidoFlow`:

1. Formulário (`Tratamento`).
2. CEP (`verificarCEP`).
3. Estoque IoT (`verificarEstoque`).
4. Fornecedores em paralelo (scatter-gather `inserirPedidoStarkSystem` / `inserirPedidoBrRobotics`).
5. Desconto de estoque de 5% (`AplicarDescontoEstoque`).
6. Soma dos fornecedores (`TotaisFornecedores`).
7. Comissão RMI (`calcularComissao`).
8. Frete legado (`calcularFrete`).
9. Confirmação pelo teclado (`ConfirmacaoPedido`).
10. Gravação no banco (`GravarPedidoNewTec`).
11. Cartão (`processarPagamento`).
12. Registro do pagamento (`RegistrarPagamentoNewTec`).
13. Nota fiscal (`emitirNotaFiscal`).
14. Página de resultado (`PaginaResultadoPedido`).

Os padrões de projeto observados e seguidos nesta etapa:

| Padrão | Como aparece no projeto |
|---|---|
| Objeto canônico | Um bean `Pedido` percorre o fluxo inteiro |
| Componentes Java | Classes com um único método público que recebe e devolve o `Pedido` |
| Erros | Erros de negócio lançados como `ErroIntegracaoException` (mensagem para o usuário), tratados pelo `catch-exception-strategy` com `ErroUtil` e `PaginaErro` |
| Configuração | Em `mule-app.properties`, injetada por `singleton-object` (padrão do `CalculoFrete`) |
| Acesso ao banco | Concentrado em `NewTecDao` |
| Fontes Java | Em ASCII, com acentos como `ç` |

Faltavam as quatro funcionalidades abaixo. Cada uma foi encaixada nesses padrões.

## 2. Visão do fluxo após a complementação

```
... pagamento -> RegistrarPagamentoNewTec -> emitirNotaFiscal
                 -> salvarPedidoS3            (NOVO, síncrono)
                 -> enviarEmailCliente        (NOVO, síncrono)
                 -> async { enviarRelatorioVendas }   (NOVO, assíncrono)
                 -> PaginaResultadoPedido     (existente; exibe também o B2B)

GET /relatorio -> relatorioVendasFlow -> enviarRelatorioVendas   (NOVO)
```

Os pontos de inserção ficam todos no ramo `when #[payload.isConfirmado()]`. Em um pedido cancelado nada é salvo, enviado ou cobrado, como já acontecia.

## 3. Amazon S3

**Requisito.** O pedido consolidado deve ser armazenado na nuvem pelo número do pedido. O objeto deve conter:

- dados do cliente;
- código e valor de cada fornecedor;
- frete;
- número da transação, operadora e taxa;
- número da nota fiscal;
- valor total.

**Implementação.** A classe é `PersistirPedidoS3`, chamada pelo sub-flow `salvarPedidoS3` como `singleton-object`. As propriedades `s3.bucket`, `s3.regiao`, `s3.accessKey`, `s3.secretKey` e `s3.prefixo` são injetadas como no `CalculoFrete`.

- **Chave:** `{prefixo}{codigoNewTec}.json` (ex.: `pedidos/15.json`). O `codigoNewTec` é a identity gerada pelo `NewTecDao.inserir` na confirmação, ou seja, o número do pedido.
- **Conteúdo:** JSON montado em `gerarJson(Pedido)` com todos os campos exigidos, mais o detalhamento por fornecedor: subtotal dos itens, desconto B2B, valor cobrado, desconto de estoque e total.
- **Comunicação:** `PUT` HTTPS em `https://{bucket}.s3.{regiao}.amazonaws.com/{chave}`, com assinatura **AWS Signature Version 4** calculada só com classes do JDK 8 (`MessageDigest`, `Mac`/HmacSHA256). Os cabecalhos assinados são `host`, `x-amz-content-sha256` e `x-amz-date`.
- **Por que não o conector do Exchange ou o AWS SDK:** o conector precisa ser instalado no Studio, e o SDK traz muitos jars com risco de conflito com as bibliotecas do Mule 3.9. A API REST é a interface oficial do S3 e não acrescenta nenhuma dependência.
- **Posição no fluxo:** depois de `emitirNotaFiscal`, porque o objeto precisa conter o número da NF. A Figura 1 desenha o S3 antes da NF; prevaleceu o texto do enunciado, que pede o número da NF no objeto.
- **Erros:** sem configuração (`PREENCHER...`), resposta HTTP diferente de 2xx (com `Code` e `Message` do XML de erro do S3) ou falha de rede geram uma `ErroIntegracaoException`. Ela chega ao usuário pelo tratamento de erros já existente.
- **Operações:** apenas armazenamento (PUT Object). O enunciado não prevê leitura ou recuperação a partir do S3, então nenhuma foi inventada.

## 4. Geração do Excel

**Requisito.** Consultar a base de pedidos, gerar um relatório Excel com as vendas efetuadas no dia, com todos os dados disponíveis na tabela de pedidos, e enviá-lo ao gerente.

| Classe | Papel | Origem |
|---|---|---|
| `NewTecDao.listarPedidosDoDia()` | `SELECT * FROM pedidos WHERE CAST(data_hora AS DATE) = CURRENT_DATE ORDER BY codigo`; cada linha vira um `LinkedHashMap` coluna → valor, na ordem da tabela | Método novo na classe de acesso já existente |
| `ObterPedidosDoDia.obter(Object)` | Componente que dispara a consulta; aceita qualquer payload (o `Pedido` no fim do fluxo ou o GET `/relatorio`) | Substitui o `ObterPedidos` simulado do serviço isolado `relatorioexcel` |
| `GerarRelatorioVendas.gerar(List)` | Planilha `.xls` com **Apache POI 3.14** (HSSF), aba "Vendas do dia" | Estilos de cabeçalho e célula copiados do `GerarRelatorio` do `relatorioexcel` |

**Organização da planilha:**

- uma linha por pedido;
- uma coluna para cada coluna da tabela `PEDIDOS` (`CODIGO`, `DATA_HORA`, `STATUS`, `CLIENTE`, …, `NUMERO_NOTA_FISCAL`);
- DECIMAL vira número com formato `#,##0.00`, TIMESTAMP vira texto `dd/MM/yyyy HH:mm:ss`;
- sem vendas no dia, a planilha traz apenas o aviso "Nenhuma venda registrada hoje".

**Encaminhamento.** Os bytes viram anexo (`set-attachment`, `Relatorio_de_Vendas.xls`, `application/vnd.ms-excel`, como no `relatorioexcel`) do e-mail ao gerente.

**Dependência.** `lib/poi-3.14-20160307.jar` (o mesmo jar do material do professor), referenciado no `.classpath`.

## 5. E-mails

O envio usa o transporte `smtps` do Mule 3.9, como nos serviços isolados `newtec` e `relatorioexcel`. As credenciais desses serviços foram mantidas, agora em `mule-app.properties` (`email.*`).

| E-mail | Disparo | Destinatário | Conteúdo | Modo |
|---|---|---|---|---|
| Confirmação ao cliente | Pedido concluído (após NF e S3) | E-mail digitado no formulário | `EmailConfirmacaoPedido`: número do pedido NewTec, texto do `ResumoPedido` (itens e totais por fornecedor, descontos, comissão, frete, total), pagamento e link da NF | Síncrono (`enviarEmailCliente`) |
| Relatório ao gerente | Fim de cada pedido concluído e `GET /relatorio` | `email.gerente` | Texto com a quantidade de vendas + planilha anexa | Assíncrono no pedido (`<async>`), síncrono no `/relatorio` |

**Detalhes de implementação:**

- `enviarEmailCliente` guarda o `Pedido` em `flowVars.pedidoConcluido`, troca o payload pelo texto, envia e restaura o `Pedido`, que a `PaginaResultadoPedido` usa em seguida.
- No Mule 3, os atributos `to` e `subject` do e-mail são avaliados como **uma única expressão MEL**. Texto fixo misturado com `#[...]` gera "unknown class or illegal statement", o erro encontrado na etapa anterior. Por isso destinatário e assunto são montados antes em variáveis, com expressões puras (`#['NewTec - Pedido ' + payload.codigoNewTec + ' confirmado']`).
- O relatório é assíncrono por ser um processo de retaguarda: não atrasa nem altera a resposta ao cliente, e uma falha nele aparece só no console.

## 6. Descontos por quantidade

**Regras** (enunciado), por unidade, para quantidades **acima de 3**:

| Fornecedor | Desconto por quantidade | B2B (sobre o total, após a quantidade) |
|---|---|---|
| BrRobotics | Doméstico 25%, Segurança 15%, Médico 10% | 15% |
| StarkSystem | Solar 15%, Ark 10% | 10% |

**Onde ficam.** O enunciado diz que "os webservices dos fornecedores devem ser alterados para incluírem o cálculo dos descontos de quantidade e B2B". O ESB do projeto já recebe dos webservices os totais por item (`totalRoboDomestico`, …, `totalReatorArk`) e o `total` (`BrRoboticsResposta`/`StarkSystemResposta`) e trabalha só com eles. Por isso as regras foram implementadas em `CalculoPedido` de cada webservice (pasta `servicos-fornecedores/`), nos pontos de extensão `totalDoItem` (quantidade) e `totalDoPedido` (B2B) que já existiam vazios nas versões isoladas:

- `totalDoItem(qtd, preço, percentual)` aplica o percentual ao preço unitário quando `qtd > 3`;
- `totalDoPedido(soma)` aplica o B2B;
- os valores são arredondados a 2 casas.

O ESB não repete esses cálculos, o que evitaria um desconto em dobro.

**Como o resultado aparece nas demais partes:**

| Parte | Comportamento |
|---|---|
| `PedidoPeca.getSubtotalItens()` / `getValorDescontoB2B()` (novos) | Desconto B2B = soma dos itens − total cobrado pelo fornecedor (antes do desconto de estoque). Vale zero se o webservice não aplicou. |
| `ResumoPedido` (confirmação no console e e-mail) e `PaginaResultadoPedido` | Linhas "Subtotal dos itens" e "Desconto B2B do fornecedor"; os valores por item já vêm com o desconto por quantidade |
| `NotaFiscalRequisicao` (inalterada) | Já rateava entre os itens os descontos sobre o total, até `peca.getTotal()`: a nota continua fechando com o valor cobrado |
| `AplicarDescontoEstoque`, `TotaisFornecedores`, comissão (inalterados) | Seguem usando o total devolvido pelo webservice, agora com os descontos |
| JSON do S3 | `subtotalItens`, `descontoB2B`, `valorCobradoFornecedor`, `descontoEstoque` e `total` por fornecedor |
| Excel | Reflete os totais gravados na tabela (`TOTAL_BRROBOTICS`, `TOTAL_STARKSYSTEM`, …); a estrutura da tabela não mudou |

**Exemplo do enunciado** (4 domésticos com reator solar): BrRobotics `0,85 × (900 × 0,75 × 4)` = R$ 2.295,00; StarkSystem `0,9 × (1500 × 0,85 × 4)` = R$ 4.590,00.

## 7. Comunicação entre os componentes novos e os existentes

| Novo componente | Usa | É usado por |
|---|---|---|
| `PersistirPedidoS3` | `Pedido`, `PecasPedido`, `PedidoPeca` (B2B), `ErroIntegracaoException` | Sub-flow `salvarPedidoS3` |
| `EmailConfirmacaoPedido` | `ResumoPedido`, `Pedido` | Sub-flow `enviarEmailCliente` |
| `ObterPedidosDoDia` | `NewTecDao.listarPedidosDoDia` | Sub-flow `enviarRelatorioVendas` |
| `GerarRelatorioVendas` | Apache POI | Sub-flow `enviarRelatorioVendas` |
| `CalculoPedido` (WS) | Modelo `Pedido` de cada WS | `BrRoboticsService`/`StarkSystemService`, consumidos pelo ESB |

## 8. Alterações em componentes existentes (resumo e justificativa)

| Arquivo | Alteração | Justificativa |
|---|---|---|
| `integracao.xml` | Namespace `smtps`; 3 `flow-ref` + `async` no ramo confirmado; 3 sub-flows e 1 flow novos | Integrar as novas funcionalidades |
| `mule-app.properties` | Propriedades `email.*` e `s3.*` | Configuração externa, como as já existentes |
| `NewTecDao` | `listarPedidosDoDia()` | Manter o acesso ao banco numa única classe |
| `PedidoPeca`/`PedidoRobo`/`PedidoReator` | `getSubtotalItens()`, `getValorDescontoB2B()` | Exibir o B2B calculado pelo fornecedor |
| `ResumoPedido`, `PaginaResultadoPedido` | Linhas do B2B (condicionais) | Refletir os descontos no console, no e-mail e no navegador |
| `.classpath`, `lib/LEIAME.txt` | POI 3.14 | Dependência do Excel |

Nenhuma interface, assinatura ou regra existente foi alterada, e nenhuma classe existente foi substituída.

## 9. Situação e limitações

- **Validação:** conforme a orientação desta etapa, os componentes novos e alterados **não foram compilados, executados nem testados**. Foi feita uma revisão estrutural:
  - XML bem formado;
  - todo `flow-ref` aponta para um flow definido;
  - toda classe referenciada no XML existe;
  - toda propriedade `${…}` existe em `mule-app.properties`;
  - todos os métodos do `Pedido` usados pelas novas classes existem.
- **S3:** depende de bucket, credenciais e do relógio correto do computador.
- **Sem estorno:** e-mail ao cliente e S3 são síncronos. Uma falha neles aborta o fluxo depois do pagamento e da NF, sem estorno, porque os serviços de cartão não oferecem estorno após o COMMIT.
- **Webservices:** os descontos só aparecem depois que os dois `CalculoPedido.java` forem substituídos nos projetos NetBeans e reimplantados no GlassFish.
