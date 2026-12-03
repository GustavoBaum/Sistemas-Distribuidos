# Relatório técnico — Integração dos serviços do Projeto NewTec

## 1. Visão geral

O projeto integra, por meio do **Mule ESB 3.9**, o processo de vendas on-line da NewTec descrito na Figura 1 do enunciado. O portal recebe o pedido por formulário web. A partir dele, o ESB orquestra doze serviços heterogêneos (REST, SOAP, Java/RMI, socket TCP proprietário, aplicação de linha de comando, XML/HTTP, JDBC, SMTP e Amazon S3) até devolver ao cliente a confirmação da compra com o link da nota fiscal.

Ponto de partida:

- **Serviços isolados** (`ProjetoNewTec.rar`): cada etapa do processo implementada e testada como um projeto Mule ou NetBeans separado.
- **Projeto parcialmente integrado** (`projetointegrado.rar`): continha apenas o formulário, um scatter-gather para os fornecedores, a chamada MasterCard e a chamada RMI. A análise encontrou estes problemas:
  - o envelope SOAP da StarkSystem usava campos que não existem no contrato (`itens`, `total`, `codigo`) e a resposta não era lida;
  - a classe `PagamentoMasterCard` recebia a `String` de resumo, e não uma `RequisicaoCartaoCredito`;
  - o RMI recebia o resultado do cartão em vez do valor a comissionar;
  - faltavam o CEP, o estoque, o frete, a confirmação, o pagamento Visa, a nota fiscal, o banco de dados, o S3, os e-mails e o relatório Excel.

Por isso, a estrutura do projeto Eclipse/Studio foi aproveitada (nome, `.project`, `mule-project.xml`, `log4j2`, imagens), mas o fluxo foi reconstruído a partir dos serviços isolados.

## 2. Arquitetura e responsabilidades

| # | Etapa (Figura 1) | Serviço / componente | Tecnologia / protocolo | Onde roda |
|---|---|---|---|---|
| 0 | Acessa o portal NewTec | `portalNewTecFlow` + `docroot/index.html` | HTTP (static resource) | Mule :8085 |
| 1 | Recebe o pedido | `Tratamento` | Java (Map → Pedido) | Mule |
| 2 | Verifica CEP | CEPService UFSC | REST/JSON GET | Internet |
| 3 | Verifica estoque | StarkSystem/BrRobotics EstoqueService (IoT) | REST/JSON GET | Internet (vercel) |
| 4 | Insere pedido Reator | StarkSystemService + cálculo de descontos + BD | SOAP/XML POST | GlassFish 4.0 :8080 / Derby |
| 4 | Insere pedido Robô | BrRoboticsService + cálculo de descontos + BD | REST/JSON POST | GlassFish 4.0 :8080 / Derby |
| 5 | Calcula taxa de comissão | CalculoComissaoService | Java RMI | JVM 8 :11099 |
| 6 | Calcula valor do frete | calculoFrete-* (legado) | Linha de comando | Processo filho do Mule |
| 7 | Confirmar o pedido | `ConfirmarPedido` | Java (teclado/System.in) | Console do Mule |
| 8 | Processamento cartão | Visa / Mastercard Payment Service | Socket TCP proprietário | JVM 8 :8900 / :8901 |
| 9 | Emissão da nota fiscal | notafiscal-service (legado .jar) | XML via POST/HTTP | JVM 17+ :8903 |
| 10 | Insere pedido no BD | `Dao` | JDBC Derby | Derby :1527 (NewTec) |
| 11 | Salva pedido na nuvem | `PersistirPedidoS3` | HTTPS REST S3 + AWS SigV4 | Amazon S3 |
| 12 | E-mail ao cliente | smtps outbound | SMTP/SSL (Gmail) | Internet |
| 13 | Relatório Excel ao gerente | `ObterPedidos` + `GerarRelatorio` + smtps | JDBC + Apache POI + SMTP | Mule (assíncrono) |
| 14 | Retorno ao cliente | `ImprimirPedido.gerarHtml` | HTTP (HTML) | Navegador |

**Projetos auxiliares**, executados fora do Mule:

- BrRobotics e StarkSystem (NetBeans/GlassFish);
- comissão, Visa e Mastercard (Eclipse);
- nota fiscal e frete (legados);
- bancos Derby.

## 3. Fluxo completo da aplicação

### 3.1 Inicialização

Ao subir, o Mule faz estas configurações:

- carrega `mule-app.properties`;
- cria os beans Spring `verificador` (`VerificarRespostaServico`) e `persistirS3` (`PersistirPedidoS3`, com as credenciais do S3);
- registra o listener HTTP na porta 8085;
- cria as configurações de requisição HTTP (CEP, estoques, GlassFish e nota fiscal);
- cria o conector RMI, com `java_policy` e o registry `rmi://127.0.0.1:11099`.

Os serviços externos precisam estar no ar antes do primeiro pedido (ordem no LEIAME, seção 4).

### 3.2 Processamento de um pedido (`pedidoNewTecFlow`)

1. **Formulário → Pedido.** O `POST /tratarForm` chega como `Map`. `Tratamento` executa estes passos:
   - calcula as quantidades (cada robô leva um reator, como no serviço `controleestoque`);
   - normaliza CPF, telefone e CEP para apenas dígitos, porque a NF exige números;
   - valida os campos obrigatórios, a bandeira, o cartão de 16 dígitos e a validade MM/aaaa.

   Se algum dado for inválido, o fluxo é abortado antes de qualquer chamada externa.
2. **CEP.** `GET /CEPService/getCepInfo/{cep}`. Um enricher grava `logradouro`, `bairro`, `localidade` e `uf` no Pedido. O status 204 (CEP inválido) aborta o processo.
3. **Fornecedores em paralelo (scatter-gather).** Em cada ramo:
   - `TratarPedidoReator`/`TratarPedidoRobo` monta o pedido de peças;
   - `GET /api` do IoT grava o indicador `desconto` (0 ou 1);
   - o pedido é inserido no fornecedor:
     - **StarkSystem:** envelope SOAP gerado por `parse-template` (`templates/starksystem-inserirPedido.xml`, valores escapados para XML). A resposta é lida por `xpath3('//return/…')` (código, total e totais por item).
     - **BrRobotics:** mapa MEL → `object-to-json` → POST. A resposta é lida por `json:` (código, total e totais por item).

   O resultado (lista de peças) é gravado em `pedido.pecas`.
4. **Consolidação.** `TratarResultadoPedido` grava no Pedido o código e o valor de cada fornecedor e o indicador de estoque, e imprime o resumo no console. O desconto de estoque é de **5%** sobre o valor do fornecedor quando `desconto = 1`.
5. **Comissão (RMI).** O ESB envia `calcularValorComComissao(float)` com `total_BrRobotics + total_StarkSystem`. O valor retornado (base × 1,15) é gravado. A comissão é calculada como retorno − base, ou seja, **15%**.
6. **Frete (legado).** O comando é `"${app.home}/frete/<binário>" <UF>`. `InvocarProcesso` executa o binário. `verificarFrete` valida a saída (`-1` = UF inválida, o que aborta o processo) e o frete é gravado no Pedido.
7. **Confirmação.** `ConfirmarPedido` imprime o resumo no console do Mule e lê o teclado de forma **síncrona**, até receber `sim`/`s` ou `não`/`nao`/`n`. Um `choice` segue para `finalizarPedidoSubFlow` ou devolve a página "Pedido cancelado".
8. **Pagamento.** Um `choice` pela bandeira:
   - DataWeave converte o Pedido em `RequisicaoCartaoCredito`, com o total em formato americano e 2 casas decimais, exigência das operadoras;
   - `PagamentoVisa` ou `PagamentoMasterCard` executa o diálogo TCP, sem alterações em relação ao serviço isolado;
   - o número da transação e o valor recebido pela empresa são gravados no Pedido; a taxa é calculada como total − recebido.
9. **Nota fiscal.** `MontaXmlNotaFiscal` gera o XML a partir do Pedido. O POST é feito com `text/xml; charset=UTF-8`, e `xpath3` lê `numeroNotaFiscal` e `urlNotaFiscal`.
10. **Banco NewTec.** `Dao.insert` grava o pedido consolidado e recebe o **código gerado pelo banco** (IDENTITY).
11. **S3.** O PUT de `pedidos/<código>.json` é assinado com AWS Signature V4. O objeto fica armazenado **pelo número do pedido**.
12. **E-mail ao cliente.** O envio é síncrono, para que uma falha chegue ao usuário, e usa o mesmo conteúdo da tela, em texto.
13. **Relatório.** Em um bloco `async`, o ESB consulta as vendas do dia (todas as colunas de `PEDIDOS`), gera o `.xls` com POI 3.14 e o envia em anexo ao gerente. O relatório também pode ser disparado por `GET /relatorio`.
14. **Resposta.** A página HTML de conclusão mostra:
    - os códigos dos pedidos (NewTec, BrRobotics e StarkSystem);
    - o valor repassado a cada fornecedor;
    - a comissão, o frete e o total cobrado do cliente;
    - os dados do cartão (transação e taxa);
    - o link da nota fiscal.

### 3.3 Regras de cálculo implementadas

| Regra | Onde | Fórmula |
|---|---|---|
| Desconto por quantidade (acima de 3 un.) | WS BrRobotics / StarkSystem (`CalculoPedido.totalDoItem`) | Doméstico 25%, Segurança 15%, Médico 10%; Solar 15%, Ark 10% |
| Desconto B2B | WS (`CalculoPedido.totalDoPedido`) | BrRobotics 15%, StarkSystem 10% sobre a soma dos itens |
| Desconto de estoque (IoT) | ESB (`TratarResultadoPedido`, `Pedido`) | 5% sobre o valor do fornecedor quando `desconto = 1` |
| Comissão | Serviço RMI | 15% × (total_BrRobotics + total_StarkSystem) |
| Frete | Legado | Tabela por UF (SP 15; MG/PR/RJ/SC 29; …) |
| Total do cliente | ESB (`Pedido.getTotal`) | Σ fornecedores com desconto de estoque + comissão + frete |
| Taxa do cartão | ESB | Total − valor recebido (Visa 5%, Mastercard 3%) |

O exemplo do enunciado (4 domésticos com reator solar) é calculado como `0,85 × (900 × 0,75 × 4) + 0,9 × (1500 × 0,85 × 4)`, ou seja, BrRobotics R$ 2.295,00 e StarkSystem R$ 4.590,00. Esse cálculo foi verificado no teste `teste_descontos_fornecedores.txt`.

**Interpretação adotada.** O enunciado diz que a NewTec "oferece" os 5% de estoque e que a comissão incide "sobre o total cobrado pelos fornecedores". Por isso:

- a comissão usa os valores retornados pelos webservices;
- o desconto de estoque reduz o valor cobrado do cliente na parcela daquele fornecedor.

## 4. Comunicação entre os serviços

- **Mensagem canônica.** Um único bean `br.furb.dsc.Pedido` percorre o fluxo. Os enrichers chamam cada serviço sem perder o pedido e gravam somente os campos retornados.
- **Paralelismo.** O scatter-gather executa os dois fornecedores ao mesmo tempo. Os ramos só leem o Pedido original e cada um produz o seu `PedidoPeca`.
- **Transformações** (Message Translator):
  - Map → POJO (Java);
  - POJO → SOAP (template MEL);
  - POJO → JSON (`object-to-json`);
  - JSON/XML → POJO (`json:` e `xpath3`);
  - POJO → objeto da operadora (DataWeave);
  - POJO → XML da NF (Java);
  - POJO → JSON do S3 (Java);
  - POJO → HTML/texto (Java).
- **Roteamento** (Content-Based Router): `choice` pela confirmação e pela bandeira do cartão.
- **Configuração externa:** hosts, portas, binário de frete, SMTP e S3 ficam em `mule-app.properties`.

## 5. Integração com os bancos de dados

| Banco | Quem grava | Tabela | Observações |
|---|---|---|---|
| BrRobotics | `DAOPedido` (GlassFish) | `ROOT.PEDIDOS` | `codigo` IDENTITY, retornado pelo WS |
| StarkSystem | `DAOPedido` (GlassFish) | `ROOT.PEDIDOS` | `codigo` IDENTITY, retornado pelo WS |
| NewTec | `Dao` (Mule) | `ROOT.PEDIDOS` | Pedido consolidado, `data_pedido`, valores em DECIMAL(12,2) |

Os scripts estão em `servicos-auxiliares/banco-de-dados`.

- **BrRobotics e StarkSystem:** a estrutura segue o PDF, exceto `codigo NUMERIC(10)`, que virou `INTEGER GENERATED ALWAYS AS IDENTITY`. O Derby só permite IDENTITY em tipos inteiros, e o `DAOPedido` isolado já não informava o código (o comentário dele cita `ddl/BrRobotics.sql`, arquivo que não estava no material).
- **NewTec:** a tabela foi estendida com todas as colunas exigidas:
  - dados do cliente;
  - código e valor de cada fornecedor;
  - frete e comissão;
  - operadora, transação e taxa do cartão;
  - número e URL da nota fiscal;
  - total.

  A coluna `data_pedido` sustenta o relatório "vendas do dia".

## 6. Participação do Mule ESB na orquestração

O Mule é o único ponto que conhece o processo inteiro. Nenhum serviço chama outro diretamente. O ESB é responsável por:

- receber o pedido;
- adaptar cada protocolo (HTTP/REST, SOAP, RMI, processo do SO, socket via componente Java, JDBC, SMTP e S3);
- aplicar as regras de negócio da NewTec (desconto de estoque, total e confirmação);
- controlar a sequência e o paralelismo;
- centralizar o tratamento de falhas.

Os fluxos e subfluxos são:

| Fluxo / subfluxo | Função |
|---|---|
| `portalNewTecFlow` | Serve o formulário e as imagens |
| `pedidoNewTecFlow` | Etapas 1 a 7 e tratamento de erros |
| `finalizarPedidoSubFlow` | Etapas 8 a 14 |
| `relatorioVendasSubFlow` | Relatório Excel |
| `relatorioExcelFlow` | Disparo manual do relatório |

## 7. Tratamento de erros e particularidades dos serviços legados

- **Falha em qualquer serviço.** As chamadas HTTP aceitam qualquer status (`success-status-code-validator 0..599`) para não perder o corpo da resposta de erro. Em seguida, `VerificarRespostaServico.verificar` (chamado via `<invoke>`) lança uma exceção com a mensagem do próprio serviço nestes casos:
  - status diferente de 2xx;
  - SOAP Fault (`faultstring`);
  - JSON `{"erro:": …}` da BrRobotics;
  - 204 do CEPService.

  O `catch-exception-strategy` do fluxo principal aborta o processo e devolve uma página HTML com HTTP 500 e a mensagem mais específica da cadeia de causas (`ImprimirPedido.mensagemDeErro`). As exceções Java (RMI indisponível, `ProcessamentoPagamentoException` das operadoras, SQL e S3) seguem o mesmo caminho.
- **Frete legado.** A aplicação é um executável nativo diferente por SO. O valor `-1` indica UF inválida. A saída é validada, e `InvocarProcesso` passou a separar os argumentos respeitando aspas, para que caminhos com espaços funcionem fora do Windows.
- **Nota fiscal legada (JDK 17+).** Nos testes com JDK 21, o serviço emitia a NF, mas a URL vinha com `token=null`. O bytecode da classe `CryptUtil` usa `AES/CTS/PKCS5Padding`, combinação recusada pelo SunJCE (CTS só aceita NoPadding), e o erro é engolido em `NotaFiscal.getTokenString()`. Sem alterar o `.jar`, foi criada a camada `notafiscal-compat-jdk17.jar`:
  - contém uma `CryptUtil` com a mesma API, reproduzida a partir do `javap`;
  - usa `AES/CTS/NoPadding`;
  - é carregada antes do jar original no classpath pelos scripts `run-notafiscal-compat.*`.

  Com ela, o link abre o PDF (DANFE) normalmente.
- **Confirmação por teclado.** O leitor do `System.in` é único e sincronizado. Com pedidos simultâneos, um aguarda o outro ser respondido. Respostas inválidas repetem a pergunta.
- **Limitações de compensação.** Os webservices dos fornecedores não oferecem cancelamento, e as operadoras só permitem ROLLBACK antes do COMMIT. Por isso:
  - um cancelamento ("não") ou uma falha posterior não desfaz os pedidos já inseridos nos fornecedores;
  - uma falha após o pagamento não estorna a transação do cartão.

  O comportamento segue a ordem da Figura 1 e o requisito "abortar e retornar o erro".

## 8. Alterações realizadas durante a integração

| Componente | Alteração | Justificativa |
|---|---|---|
| WS BrRobotics / StarkSystem `CalculoPedido` | Descontos por quantidade e B2B nos pontos de extensão | Enunciado: os WS "devem ser alterados para incluírem o cálculo dos descontos" |
| Projetos NetBeans | `build.xml` e `nbproject` da aula 7 + fontes isoladas + `BrRoboticsServiceConfig`; `web.xml` sem as servlets da loja antiga | A pasta isolada tinha só o `src`; as servlets antigas não compilam com o novo `Pedido` |
| `CalculoComissaoServiceImpl` (RMI) | 1,1 → 1,15 | Enunciado: comissão de 15% |
| `Pedido` (Mule) | Unificação dos Pedido/PedidoBean de controleestoque, notafiscal, newtec e relatorioexcel; novos campos | As classes tinham o mesmo nome e pacote e não podiam coexistir |
| `PedidoPeca` / `PedidoReator` / `PedidoRobo` | Quantidades e totais por item | Contrato dos WS e itens da NF |
| `Tratamento` | Campos do cliente e do cartão; validações | Dados exigidos pela NF, pagamento e e-mail |
| `TratarPedidoReator` / `TratarPedidoRobo` | Envio de quantidades e do endereço de entrega | Contrato dos WS |
| `TratarResultadoPedido` | Desconto de estoque de 10% → **5%**; grava valores no Pedido; confirmação movida | Enunciado; ordem da Figura 1 |
| `SimulacaoInvocacao*`, `tratarDesconto`, `tratarTotalPedidoComDesconto`, `InformacaoCEP` | Não utilizadas | Substituídas pelas chamadas reais ("não usar essa classe no trabalho") |
| CEP | BrasilAPI → **CEPService UFSC** | Endereço definido no enunciado (testado online em 26/11/2026) |
| Estoque StarkSystem | `protocol="HTTPS"` na configuração | O isolado usava a porta 443 sem HTTPS |
| `MontaXmlNotaFiscal` | Frete real (antes fixo em 54,24), todos os itens com os valores cobrados, comissão como item, escape XML | Total da NF igual ao valor cobrado |
| `Dao` | Banco NewTec (antes NewTec2), código gerado pelo banco (antes aleatório), todas as colunas | Enunciado e `banco de dados.pdf` |
| `ObterPedidos` / `GerarRelatorio` | Consulta real das vendas do dia (antes 2 pedidos fixos); todas as colunas da tabela | Enunciado |
| `ImprimirPedido` | Páginas de conclusão, cancelamento e erro; texto do e-mail | Mensagem exigida pelo enunciado |
| `InvocarProcesso` | Separação de argumentos com aspas | Portabilidade entre SOs |
| `PagamentoVisa` | Só os caracteres acentuados corrompidos (�) das mensagens | Mensagens de erro legíveis ao usuário |
| Novas classes | `ConfirmarPedido`, `VerificarRespostaServico`, `PersistirPedidoS3` | Requisitos sem serviço isolado (teclado, tratamento de falhas, S3) |
| Nota fiscal | `notafiscal-compat-jdk17.jar` + scripts (jar original intacto) | Ver seção 7 |
| Inalterados | Servidores Visa e Mastercard, `RequisicaoCartaoCredito`, `ResultadoPagamentoCartaoCredito`, `ProcessamentoPagamentoException`, `PagamentoMasterCard`, binários de frete, `.jar` da NF | — |

**Divergência entre a figura e o texto.** A Figura 1 coloca "Salva pedido na nuvem" antes da nota fiscal e do banco. O texto, porém, exige que o objeto no S3 contenha o número da NF e seja armazenado pelo número do pedido, que só existe depois da inserção no banco. Prevaleceu o texto: NF → BD → S3.

**Escolha técnica para o S3.** Não havia serviço isolado para o S3. Optou-se pela API REST com assinatura SigV4 implementada só com o JDK 8, em vez do conector do Exchange ou do AWS SDK (muitos jars, com risco de conflito com as bibliotecas do Mule 3.9). A assinatura foi validada contra o vetor oficial da documentação da AWS.

## 9. Testes e resultados

Neste ambiente de desenvolvimento havia JDK 21, sem Mule/Anypoint Studio, sem GlassFish, sem servidor Derby e sem acesso de rede às APIs externas. A tabela distingue o que foi **executado** do que foi apenas **implementado**.

| Item | Situação | Evidência (`servicos-auxiliares/testes/resultados`) |
|---|---|---|
| Compilação de todas as classes do Mule (alvo Java 8) | Executado: sem erros | — |
| Compilação dos WS BrRobotics/StarkSystem (com stubs das APIs Java EE) | Executado: sem erros | — |
| Regras de desconto dos fornecedores (exemplo do enunciado e limite de 3 unidades) | Executado: 5/5 OK | `teste_descontos_fornecedores.txt` |
| Teste de integração com as mesmas classes do fluxo, na ordem do fluxo, contra o RMI, a Visa, a Mastercard, o frete legado e a NF reais (subidos localmente) | Executado: 29/29 OK (Visa) e 29/29 OK (Mastercard) | `teste_integracao_*.txt` |
| Comissão via RMI real = 15% | Executado: OK | idem |
| Frete via binário com caminho contendo espaços; UF inválida aborta | Executado: OK | idem |
| Confirmação pelo teclado ("talvez" → repete; "sim"; "não") | Executado: OK | idem |
| Pagamento real Visa (taxa de 5%) e Mastercard (3%); cartão vencido e bandeira errada geram erro | Executado: OK | idem |
| NF real: emissão, link com token e PDF aberto; soma dos itens + frete = valor do cartão | Executado: OK | `nota_fiscal_teste.pdf` |
| Erros SOAP Fault, JSON da BrRobotics, CEP 204 e NF com Content-Type errado viram mensagem ao usuário | Executado: OK | `teste_integracao_*.txt` |
| JSON do S3 válido; S3 não configurado aborta com mensagem clara | Executado: OK | `pedido_s3_teste.json` |
| Assinatura AWS SigV4 contra o vetor oficial da AWS | Executado: OK | `teste_assinatura_s3.txt` |
| Planilha Excel gerada e relida com POI | Executado: OK | `Relatorio_de_Vendas_teste.xls` |
| Tela de conclusão e e-mail | Gerados | `tela_conclusao_teste.html`, `email_cliente_teste.txt` |
| CEPService UFSC e IoT de estoque | Disponibilidade e formato verificados por consulta externa; usada fixture com a resposta real | — |
| XML do fluxo Mule | Verificado como bem formado. **Não executado no runtime Mule** (indisponível no ambiente) | — |
| GlassFish + WS + Derby (inserção e IDENTITY), `Dao`/`ObterPedidos` no Derby | **Não executados** (sem GlassFish/Derby); SQL revisado manualmente | — |
| Envio real ao S3 e ao Gmail | **Não executados** (sem credenciais AWS e sem rede) | — |

**Roteiro de validação no ambiente da disciplina** (LEIAME, seções 4 a 6):

1. Subir todos os serviços.
2. Fazer um pedido com CEP 88036002 e um cartão Visa válido; confirmar com "sim".
3. Conferir:
   - a tela de conclusão e o PDF da NF;
   - as tabelas `PEDIDOS` dos três bancos;
   - o objeto `pedidos/<código>.json` no bucket;
   - o e-mail do cliente e a planilha do gerente.
4. Repetir com "não" e com um CEP inválido, para ver o cancelamento e o tratamento de erro.

**Pontos de maior risco** (não executáveis aqui): sintaxe MEL e DataWeave no runtime 3.9.5 EE e o comportamento dos enrichers com setters sobrecarregados. Foram seguidos os mesmos padrões dos serviços isolados já testados (`json:`, `xpath3`, enrich em setters `String`, DataWeave para `RequisicaoCartaoCredito`, smtps), mas a validação final depende de uma execução no Anypoint Studio.

## 10. Limitações

- Não há compensação (estorno ou cancelamento) nos fornecedores nem no cartão; os serviços fornecidos não oferecem essas operações.
- O S3 depende de bucket e credenciais da equipe.
- O e-mail depende da senha de app do Gmail continuar válida.
- O CEPService é de homologação e o IoT fica na vercel; ambos são serviços externos fora do controle da equipe.
- A confirmação pelo console é intencionalmente síncrona e serializa pedidos concorrentes.
- O nome do cliente está limitado a 40 caracteres pelas tabelas dos fornecedores (estrutura do PDF).
