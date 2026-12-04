# Plano Mestre de Evolução: Home Maintenance Manager (CMMS/EAM Doméstico)

Este documento consolida a visão arquitetural, o modelo de dados unificado, as regras de negócio financeiras e operacionais, os requisitos de interface multi-dispositivo e as diretrizes técnicas de persistência para evoluir o aplicativo de um controle de eletrodomésticos para um **sistema completo de gestão de ativos, manutenção e previsibilidade orçamentária doméstica**.

---

## 1. Princípios Arquiteturais e Regra de Corte

O sistema importa a **estrutura de dados** do EAM/CMMS corporativo ($\text{Ativo} \rightarrow \text{Plano de Manutenção} \rightarrow \text{Ordem de Serviço} \rightarrow \text{Insumos/Custos}$), descartando burocracias de escala corporativa (aprovações multinível, papéis de usuário, SLA, workflow complexo de estados de OS).

* **Regra de Corte:** Toda entidade ou campo novo deve responder positivamente a pelo menos uma pergunta: *"Isso me ajuda a prever quanto poupar, a não perder um prazo de manutenção, a acionar uma garantia ou a decidir se vale a pena consertar um bem?"*
* **Stack Tecnológica Alvo:**
* **Frontend:** Vue 3 (Vite) com suporte a PWA (`vite-plugin-pwa`) e biblioteca responsiva de gráficos.
* **Backend:** FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic.
* **Persistência:** Banco relacional em arquivo (SQLite) + armazenamento local em disco (`app/storage.py`) para manuais e comprovantes.


* **Retrocompatibilidade:** A evolução deve ocorrer sem perda dos dados já cadastrados (`appliances`, `maintenance_items`, `supplies`, `extraordinary_maintenances`) e reaproveitando a infraestrutura existente de upload de arquivos.
* **Precisão Financeira:** Todos os valores monetários utilizam `Numeric(10, 2)` no banco e `Decimal` no Python, evitando erros de arredondamento de ponto flutuante.

---

## 2. Diretrizes Técnicas de Persistência (SQLite + SQLAlchemy + Alembic)

Para garantir estabilidade, integridade referencial e evolução segura do esquema em banco baseado em arquivo (SQLite), quatro configurações obrigatórias devem ser aplicadas na camada de dados:

### 2.1 Modo Batch no Alembic (`render_as_batch=True`)

Como o SQLite não suporta nativamente comandos completos de `ALTER TABLE` (como `DROP COLUMN`, alteração de `nullable` ou adição de chaves estrangeiras com restrições), o ambiente do Alembic (`alembic/env.py`) deve operar em modo *batch* tanto no modo offline quanto no online:

```python
context.configure(
    connection=connection,
    target_metadata=target_metadata,
    render_as_batch=True,
)

```

### 2.2 Campos Enumerados como `String` Validada no Pydantic

Para evitar recriações de tabela via *batch* sempre que uma nova categoria de ativo ou tipo de manutenção for adicionada, os campos enumerados (`category`, `status`, `plan_type`, `work_type`, etc.) são persistidos como `String(N)` simples no SQLAlchemy — sem `Enum` nativo do banco —, delegando a validação estrita dos valores permitidos aos schemas **Pydantic** (`Literal[...]` ou `enum.Enum` do Python) na camada da API. É o que a Seção 3 já assume em todos os campos classificatórios.

### 2.3 Concorrência e Integridade Referencial (`PRAGMA`)

Para suportar leituras simultâneas da interface Vue, gravações de Ordens de Serviço e tarefas agendadas em segundo plano sem erros de bloqueio (`database is locked`), além de ativar a verificação real de chaves estrangeiras (desabilitada por padrão no SQLite), o evento de conexão do SQLAlchemy (`database.py`) deve executar:

```python
from sqlalchemy import event

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()

```

### 2.4 Serialização de Propriedades Calculadas

Propriedades calculadas nos modelos SQLAlchemy (como `monthly_capex_provision` e `next_due_at`) devem ser declaradas explicitamente nos schemas de resposta Pydantic (`AssetRead`, `MaintenancePlanRead`) com `ConfigDict(from_attributes=True)`. Isso garante que o frontend em Vue consuma os valores já processados pelo backend, mantendo uma única fonte de verdade para as fórmulas financeiras.

---

## 3. Modelo de Dados Unificado (Target Schema)

```text
Location (1) ──< Asset (auto-relacionamento parent_id para sub-ativos)
                   ├──< MaintenancePlan >──< MaintenancePlanSupply >── Supply (sugestão N:N)
                   └──< WorkOrder >── (opcional) MaintenancePlan
                          ├──> ServiceProvider (opcional)
                          └──< WorkOrderSupplyUsage >── Supply (consumo real N:N)

```

### 3.1 `Location` (Novo — Hierarquia Espacial Opcional)

Permite organizar ativos da edificação e equipamentos por cômodo ou área.

* `id`: `Integer` (PK)
* `name`: `String(120)` (ex: *"Área Externa"*, *"Cozinha"*, *"Garagem"*)
* `parent_location_id`: `Integer` (FK `locations.id`, nullable — permite hierarquias como *"Área Externa > Telhado"*)
* `created_at`: `DateTime`

### 3.2 `Asset` (Evolução de `Appliance`)

Generaliza eletrodomésticos para cobrir a **edificação**, **veículos**, **equipamentos de TI/trabalho** e **sub-ativos**.

* **Identificação e Classificação:**
* `id`: `Integer` (PK)
* `parent_id`: `Integer` (FK `assets.id`, nullable — ex: *Carro* $\rightarrow$ *Jogo de Pneus*; *Casa* $\rightarrow$ *Pintura Externa*)
* `location_id`: `Integer` (FK `locations.id`, nullable)
* `category`: `String(40)` (`building`, `appliance`, `vehicle`, `it_equipment`, `other`)
* `status`: `String(40)` (`active`, `in_maintenance`, `retired`)
* `name`: `String(200)` (obrigatório)
* `brand`, `model`: `String(120)` (nullable — opcionais para imóveis/estruturas)
* `description`: `Text` (nullable)


* **Documentação e Garantia:**
* `instruction_manual_filename` / `instruction_manual_original_name` (já existentes)
* `service_manual_filename` / `service_manual_original_name` (já existentes)
* `warranty_expiry_date`: `Date` (nullable — alerta antes de gastar em reparo coberto)


* **Gestão Patrimonial e CAPEX:**
* `purchase_value`: `Numeric(10, 2)` (nullable — custo histórico de aquisição)
* `replacement_value`: `Numeric(10, 2)` (nullable — custo atual de mercado para reposição; se nulo, fallback para `purchase_value`)
* `residual_value`: `Numeric(10, 2)` (default `0.00` — valor estimado de revenda/sucata no fim do ciclo)
* `purchase_date`: `Date` (nullable)
* `useful_life_months`: `Integer` (nullable — migrar `useful_life_years * 12` dos dados existentes)


* **Medidor de Uso (Opcional — para Veículos/Geradores):**
* `current_meter`: `Integer` (nullable — ex: odômetro atual em km)
* `meter_unit`: `String(20)` (nullable — ex: `"km"`, `"horas"`)
* `created_at`: `DateTime`



### 3.3 `MaintenancePlan` (Evolução de `MaintenanceItem`)

Define a rotina preventiva recorrente de um ativo.

* `id`: `Integer` (PK)
* `asset_id`: `Integer` (FK `assets.id`, obrigatório)
* `plan_type`: `String(40)` (`preventive`, `inspection`)
* `name`: `String(200)` (obrigatório)
* `description`: `Text` (nullable)
* **Gatilhos (Tempo e/ou Uso):**
* `interval_months`: `Integer` (nullable)
* `interval_meter`: `Integer` (nullable — ex: a cada $10.000\text{ km}$)


* **Previsão Financeira (OPEX):**
* `estimated_cost`: `Numeric(10, 2)` (nullable — custo total estimado de execução, incluindo mão de obra + peças)
* **Insumos sugeridos:** ver `MaintenancePlanSupply` (§3.5) — um plano pode sugerir vários insumos, não só um; a quantidade sugerida mora no vínculo, não no plano.


* **Estado Derivado / Cache (atualizado a partir do último `WorkOrder` vinculado):**
* `last_performed_at`: `Date` (nullable)
* `last_performed_meter`: `Integer` (nullable)
* `created_at`: `DateTime`



### 3.4 `WorkOrder` (Unifica `ExtraordinaryMaintenance` e Conclusões de Preventiva)

Registro permanente e imutável de **toda intervenção realizada** em um ativo.

* `id`: `Integer` (PK)
* `asset_id`: `Integer` (FK `assets.id`, obrigatório)
* `maintenance_plan_id`: `Integer` (FK `maintenance_plans.id`, nullable — quando preenchido, reinicia o ciclo daquele plano)
* `provider_id`: `Integer` (FK `service_providers.id`, nullable)
* `work_type`: `String(40)`:
* `preventive`: Execução de plano programado (OPEX previsto).
* `corrective`: Reparo de quebra/falha imprevista (OPEX imprevisto; entra no cálculo de saúde do ativo).
* `upgrade`: Intervenção extraordinária/reforma que estende a vida útil ou valor do bem (CAPEX).


* `performed_at`: `Date` (obrigatório)
* `meter_at_execution`: `Integer` (nullable — atualiza `Asset.current_meter` se for maior que o registro atual)
* `description`: `Text` (obrigatório)
* `cost`: `Numeric(10, 2)` (default `0.00` — valor total pago)
* `extends_life_months`: `Integer` (nullable — se preenchido em um `upgrade`, incrementa `Asset.useful_life_months`)
* `receipt_filename` / `receipt_original_name`: `String(255)` (nullable — anexo de NF/recibo via `app/storage.py`)
* `notes`: `Text` (nullable)
* `created_at`: `DateTime`

### 3.5 `Supply`, `MaintenancePlanSupply` e `WorkOrderSupplyUsage` (Controle Real de Estoque)

* **`Supply`:** Mantém `id`, `name`, `sku`, `description`, `unit`, `quantity_in_stock` (`default=0`) e adiciona `unit_cost: Numeric(10, 2)` (nullable — para valorar o estoque e estimar custos de reposição). Remove `maintenance_item_id` — o vínculo com planos deixa de ser direto (1 insumo → 1 item) e passa a ser N:N via `MaintenancePlanSupply`, já que um mesmo insumo pode servir a vários planos e um plano costuma sugerir mais de um insumo.
* **`MaintenancePlanSupply` (Novo — tabela de junção, substitui o antigo `default_supply_id` único):**
* `id`: `Integer` (PK)
* `maintenance_plan_id`: `Integer` (FK `maintenance_plans.id`, cascade delete)
* `supply_id`: `Integer` (FK `supplies.id`)
* `default_quantity`: `Integer` (default `1` — quantidade sugerida ao abrir uma OS a partir deste plano)
* **`WorkOrderSupplyUsage` (Novo):**
* `id`: `Integer` (PK)
* `work_order_id`: `Integer` (FK `work_orders.id`, cascade delete)
* `supply_id`: `Integer` (FK `supplies.id`)
* `quantity_used`: `Integer` (obrigatório — desconta a quantidade real de `Supply.quantity_in_stock` sem bloquear a gravação caso o saldo fique negativo ou zero).

Como um `WorkOrder` pode ter quantas linhas de `WorkOrderSupplyUsage` forem necessárias — não só as sugeridas pelo plano via `MaintenancePlanSupply` —, isso cobre diretamente a prática comum de aproveitar uma manutenção (programada ou corretiva) para trocar outras peças além da prevista, e de registrar em `notes` a avaliação de desgaste de componentes vizinhos observados durante a intervenção, mesmo quando não são substituídos naquele momento.



### 3.6 `ServiceProvider` (Novo — Agenda Técnica Enxuta)

* `id`: `Integer` (PK)
* `name`: `String(150)` (obrigatório)
* `specialty`: `String(100)` (nullable — ex: *"Refrigeração"*, *"Elétrica"*, *"Mecânica"*)
* `phone`: `String(40)` (nullable)
* `email`: `String(120)` (nullable)
* `notes`: `Text` (nullable)
* `created_at`: `DateTime`

---

## 4. Regras de Negócio: Motores de Alerta e Finanças

### 4.1 Motor de Alertas (`ForecastService`)

Para cada `MaintenancePlan` pertencente a um ativo com `status == "active"`:

1. **Cálculo por Tempo:**

$$\text{next\_due\_at} = \text{last\_performed\_at} + \text{interval\_months}$$


2. **Cálculo por Uso (quando aplicável):**

$$\text{next\_due\_meter} = \text{last\_performed\_meter} + \text{interval\_meter}$$


3. **Classificação de Status (prevalece o critério mais crítico entre tempo e medidor):**
* `unscheduled`: Nunca executado ($\text{last\_performed\_at} = \emptyset \land \text{last\_performed\_meter} = \emptyset$).
* `overdue`: $\text{Data Atual} > \text{next\_due\_at}$ **ou** $\text{current\_meter} > \text{next\_due\_meter}$.
* `due_soon`: Vence nos próximos $30\text{ dias}$ **ou** o saldo restante do medidor é inferior a $10\%$ do intervalo (revisão deliberada do limiar de 15 dias usado hoje no badge do Forecast em produção — a Fase 2 deve atualizar esse valor no código existente):

$$\text{next\_due\_meter} - \text{current\_meter} \le 0{,}10 \times \text{interval\_meter}$$


* `ok`: Dentro do prazo.


4. **Verificação de Estoque:** Para cada insumo sugerido do plano via `MaintenancePlanSupply`, se $\text{quantity\_in\_stock} < \text{default\_quantity}$, sinalizar alerta complementar `missing_supply` (um plano pode ter mais de um insumo em falta simultaneamente).

### 4.2 Motor de Previsibilidade Financeira (`FinancialService`)

O sistema fornece **duas visões complementares** para o planejamento orçamentário doméstico:

#### A. Visão de Poupança Mensal (Aporte Consolidado para Reserva)

1. **Cota Mensal de Reposição ($\text{CAPEX}_{\text{mensal}}$):**

$$\text{CAPEX}_{\text{mensal}} = \sum_{i \in \text{Ativos Ativos}} \frac{\max\left(0,\; V_{\text{base}, i} - V_{\text{residual}, i}\right)}{N_{\text{meses}, i}}$$



Onde $V_{\text{base}, i} = \text{replacement\_value}_i$ (ou $\text{purchase\_value}_i$, caso o valor de reposição não esteja preenchido) e $N_{\text{meses}, i} = \text{useful\_life\_months}_i$.
2. **Cota Mensal de Preventivas ($\text{OPEX}_{\text{prev}}$):**

$$\text{OPEX}_{\text{prev}} = \sum_{j \in \text{Planos Ativos}} \frac{C_{\text{efetivo}, j}}{I_{\text{meses}, j}}$$



Onde $C_{\text{efetivo}, j}$ segue a ordem de prioridade:
1. $\text{estimated\_cost}_j$ do próprio plano, se preenchido;
2. Média aritmética histórica de $\text{WorkOrder.cost}$ das execuções anteriores daquele plano **com** $\text{work\_type} = \text{preventive}$ — execuções corretivas vinculadas ao mesmo plano (ex.: troca antecipada por quebra) são excluídas desta média porque já entram integralmente no $\text{Buffer}_{\text{OPEX}}$ abaixo, evitando contar o mesmo gasto duas vezes;
3. $0{,}00$ (sinalizando o item na interface como *"sem estimativa"* para não mascarar o orçamento).


3. **Contingência de Corretivas ($\text{Buffer}_{\text{OPEX}}$):**

$$\text{Buffer}_{\text{OPEX}} = \frac{1}{12} \sum_{k \in \text{Corretivas}_{12\text{m}}} \text{WorkOrder.cost}_k$$


4. **Aporte Mensal Total Recomendado ($A_{\text{total}}$):**

$$A_{\text{total}} = \text{CAPEX}_{\text{mensal}} + \text{OPEX}_{\text{prev}} + \text{Buffer}_{\text{OPEX}}$$



#### B. Visão de Fluxo de Caixa Futuro (`GET /api/budget/forecast?months=12`)

Projeta mês a mês (nos próximos $M$ meses) exatamente **quando** cada `MaintenancePlan` vai vencer (a partir de $\text{next\_due\_at}$ e $\text{interval\_months}$) e qual desembolso ocorrerá naquele mês específico, identificando meses com acúmulo de vencimentos.

### 4.3 Indicador de Saúde Econômica do Ativo (TCO e Regra dos 50%)

Na ficha de cada `Asset`, o sistema calcula em tempo real:

* **Custo Total de Propriedade ($\text{TCO}$):**

$$\text{TCO} = \text{purchase\_value} + \sum_{k \in \text{WorkOrders do Ativo}} \text{cost}_k$$


* **Percentual de Vida Útil Consumida ($P_{\text{vida}}$):**

$$P_{\text{vida}} = \frac{\text{Meses desde } \text{purchase\_date}}{\text{useful\_life\_months}} \times 100$$


* **Índice de Fadiga Corretiva em 12 Meses ($I_{\text{fadiga}}$):**

$$I_{\text{fadiga}} = \frac{\sum_{k \in \text{Corretivas}_{12\text{m}}} \text{cost}_k}{V_{\text{base}}}$$


* **Alerta de Substituição** — as duas condições abaixo são independentes entre si, para que um bem ainda novo mas com fadiga corretiva alta (um "limão") não deixe de ser alertado só por não ter atingido 50% da vida útil:
* **Amarelo:** $P_{\text{vida}} \ge 50\%$ **e** $I_{\text{fadiga}} \ge 0{,}30$.
* **Crítico:** $I_{\text{fadiga}} \ge 0{,}50$, independentemente de $P_{\text{vida}}$.
* Em ambos os casos, o alerta recomenda avaliar a baixa do bem utilizando o Fundo de Reposição.

---

## 5. Requisitos de Responsividade e Experiência Multi-Dispositivo

O frontend em Vue 3 deve ser projetado sob a diretriz **Mobile-First para Operação** e **Desktop-First para Análise**, adaptando-se fluidamente a três faixas de resolução:

### 5.1 Breakpoints e Contextos de Uso

* **Mobile ($< 768\text{px}$ — Smartphones):**
* **Contexto:** Uso em campo (na oficina mecânica, diante de um técnico em casa, na loja de materiais ou ao lado do equipamento).
* **Comportamento:**
* Navegação principal via **Barra Inferior Fixa (Bottom Navigation)** com acesso às 4 seções principais (*Início/Alertas*, *Ativos*, *Estoque*, *Orçamento*) e botão de ação primária (`+ OS`) na zona do polegar.
* Substituição de tabelas densas por **Cards Empilhados** com hierarquia visual clara (status, ativo, vencimento e botão de ação direta).
* Formulários de registro de OS otimizados para toque: inputs numéricos com teclado numérico nativo (`inputmode="decimal"` / `"numeric"`), seletores tipo *stepper* (`-` / `+`) para quantidade de insumos e integração nativa com câmera do dispositivo (`capture="environment"`) para fotografar recibos e notas fiscais na hora.




* **Tablet ($768\text{px}$ a $1024\text{px}$ — Modo Retrato e Paisagem):**
* **Contexto:** Inspeção domiciliar em movimento pela casa (conferência de estoque na garagem/despensa ou vistoria de cômodos).
* **Comportamento:**
* Grid adaptativo de **2 colunas** para cards de resumo e listas de ativos.
* Navegação via **Barra Lateral Retrátil (Drawer)** ou barra superior compacta.
* Modais de registro apresentados como painéis centralizados de largura média (`max-w-2xl`), preservando o contexto visual da tela de fundo.




* **Desktop ($> 1024\text{px}$ — Monitores):**
* **Contexto:** Planejamento financeiro, análise de TCO, cadastro inicial em lote, consulta de manuais técnicos em PDF e revisão anual de patrimônio.
* **Comportamento:**
* Layout em **Grid de 12 colunas** com navegação lateral fixa ou barra superior completa.
* Exibição simultânea de painéis analíticos (cards de CAPEX/OPEX no topo, lista de alertas à esquerda e gráfico de fluxo de caixa previsto à direita).
* **Tabelas Densas Interativas** para histórico de Ordens de Serviço, Estoque e Revisão Anual, com ordenação, filtros combinados (categoria, cômodo e prestador) e edição rápida.
* Visualizador integrado (ou em aba dedicada) para leitura rápida de manuais técnicos e notas fiscais em PDF.





### 5.2 Padrões Transversais de UI/UX

* **PWA (Progressive Web App):** Configuração via `vite-plugin-pwa` (`manifest.json` e ícones) para permitir instalação na tela inicial do smartphone/tablet em modo *standalone*.
* **Alvos de Toque (Touch Targets):** Área mínima interativa de $44 \times 44\text{ px}$ para botões, links e controles em dispositivos touch (`@media (pointer: coarse)`).
* **Gráficos Responsivos:** Uso de biblioteca responsiva (ex: `Chart.js` ou `ApexCharts`) com tooltips acessíveis tanto por *hover* (mouse) quanto por *toque* (mobile/tablet).

---

## 6. Roadmap de Desenvolvimento (Fases Incrementais)

Cada fase abaixo é autocontida, testável e mantém a aplicação 100% funcional após cada entrega. Fase é um **milestone**, não um PR único: cada fase deve ser quebrada em PRs menores e incrementais sempre que fizer sentido (ex.: blindagem do banco separada da criação dos modelos, separada do script de dados) — essa é a prática padrão do projeto a partir de agora, não uma exceção desta fase.

### Fase 1: Migração do Núcleo de Dados e Blindagem SQLite (Backend)

* **Objetivo:** Substituir a estrutura centrada apenas em eletrodomésticos pela estrutura de ativos gerais e histórico unificado, aplicando as configurações de estabilidade do SQLite.
* **Tarefas:**
* Configurar `render_as_batch=True` no `alembic/env.py` e os `PRAGMA` (`WAL`, `foreign_keys=ON`, `busy_timeout`) no `database.py`.
* Criar modelos `Location`, `Asset`, `MaintenancePlan`, `MaintenancePlanSupply`, `WorkOrder`, `WorkOrderSupplyUsage` e `ServiceProvider`, com os campos classificatórios como `String(N)` validados no Pydantic (ver §2.2).
* Escrever **migração Alembic com script de dados**:
1. Migrar registros de `appliances` para `assets` (`category='appliance'`, `useful_life_months = useful_life_years * 12`).
2. Migrar `maintenance_items` para `maintenance_plans` e `extraordinary_maintenances` para `work_orders` (`work_type='corrective'`).
3. Para cada `MaintenancePlan` que já possua `last_performed_at`, gerar um `WorkOrder` retroativo (`work_type='preventive'`, `cost=0`, `notes='Histórico migrado'`) para preservar a linha do tempo.

(Sem necessidade de backup prévio: o ambiente ainda não está em produção. Revisitar esse passo quando houver dados reais em jogo.)


* Atualizar schemas Pydantic (expondo propriedades calculadas) e rotas CRUD (`/api/assets`, `/api/locations`, `/api/providers`, `/api/work-orders`).


* **Critério de Conclusão:** Todos os dados antigos migrados sem perdas; suíte de testes validando integridade referencial, baixa de estoque e recálculo de ciclos.

### Fase 2: Fluxo Operacional, Histórico Unificado e Shell Responsivo (Frontend Vue)

* **Objetivo:** Adaptar a interface para gerenciar qualquer tipo de ativo em mobile, tablet e desktop e transformar a conclusão de manutenção em uma Ordem de Serviço completa.
* **Tarefas:**
* Implementar layout base responsivo: **Bottom Bar** no mobile ($< 768\text{px}$), **Drawer/Grid 2 colunas** no tablet ($768\text{–}1024\text{px}$) e **Grid 12 colunas** no desktop ($> 1024\text{px}$).
* **Formulário de Ativo Dinâmico:** Exibir campos contextuais conforme `category` (*Marca/Modelo* e *Garantia* para `appliance`/`it_equipment`; *Odômetro* para `vehicle`; *Localização* e *Sub-ativos* para `building`).
* **Formulário de Ordem de Serviço (`WorkOrder`):** Apresentar como *Bottom Sheet / Tela Cheia* no mobile (com upload via câmera e steppers `-`/`+` para insumos) e *Modal Centralizado* no tablet/desktop.
* **Almanaque do Ativo:** Exibir linha do tempo unificada (cards no mobile; tabela detalhada no desktop), lista de sub-ativos e manuais/recibos anexados.
* Criar telas CRUD enxutas para `Locations` e `ServiceProviders`.


* **Critério de Conclusão:** Fluxo completo funcionando fluidamente nas três faixas de resolução, com baixa real de estoque e recálculo automático de `next_due_at` / `next_due_meter`.

### Fase 3: Inteligência Financeira (Dashboard de Orçamento e TCO)

* **Objetivo:** Entregar o cálculo exato da poupança mensal recomendada e os alertas de fadiga econômica dos bens.
* **Tarefas:**
* Implementar `FinancialService` no backend com endpoints:
* `GET /api/budget/summary` ($\text{CAPEX}_{\text{mensal}} + \text{OPEX}_{\text{prev}} + \text{Buffer}_{\text{OPEX}}$, quebrado por categoria).
* `GET /api/budget/forecast?months=12` (Fluxo de caixa projetado mês a mês).
* `GET /api/budget/history?from&to` (Realizado vs. Estimado por período e categoria).


* Criar tela responsiva **Orçamento & Patrimônio (`Budget`)**:
* Card principal destacando o **Aporte Mensal Recomendado** (separando Fundo de Reposição vs. Fundo de Manutenção).
* Gráfico de barras responsivo com projeção de desembolsos nos próximos 12 meses.
* Indicadores de $\text{TCO}$, $P_{\text{vida}}$ e alertas de fadiga corretiva ($I_{\text{fadiga}}$) nos cards/tabelas de ativos.




* **Critério de Conclusão:** Cálculos financeiros validados contra os dados cadastrados; itens sem estimativa devidamente sinalizados na UI.

### Fase 4: Automação, PWA, Alertas Ativos e Governança Anual

* **Objetivo:** Tornar o sistema proativo e instalável no dispositivo móvel, facilitando a manutenção da base ao longo dos anos.
* **Tarefas:**
* **Suporte PWA:** Configurar `vite-plugin-pwa` com manifesto, ícones e cache de assets estáticos para instalação nativa em smartphones e tablets.
* **Feed iCalendar (`GET /api/calendar/feed.ics`):** Gerar feed `.ics` dinâmico com os vencimentos de `MaintenancePlan` e expiração de garantias para assinatura no Google Calendar / Apple Calendar.
* **Notificações Ativas:** Tarefa agendada semanal (APScheduler no FastAPI, operando com SQLite em modo WAL) disparando resumo de itens `overdue`, `due_soon` e `missing_supply` via Webhook (Telegram/Discord/ntfy) ou e-mail.
* **Assistente de Revisão Anual:** Tela responsiva para atualizar em lote `replacement_value` (ajuste inflacionário) e `useful_life_months` (extensão de vida útil para bens conservados) — apresentada como grade editável no desktop e cards sequenciais no mobile/tablet.


* **Critério de Conclusão:** App instalável via PWA, calendário `.ics` sincronizando prazos e revisão anual atualizando projeções em lote sem conflitos de gravação no SQLite.

### Fase 5: Redesign Visual, Internacionalização e Exportação de Dados

* **Objetivo:** Adotar a nova identidade visual do design system "Meadow & Paper" (portada para variáveis CSS, sem adotar Tailwind — ver `DECISIONS.md`), com navegação responsiva revisada, modo escuro, suporte a múltiplos idiomas e exportação de dados em lote.
* **Tarefas:**
* **Tokens visuais:** Portar cores, tipografia, espaçamento, raios e `motion` do DS para `style.css` como variáveis CSS. Preservar o estado `overdue` e o gráfico de 12 meses do Budget (ambos ausentes nos mockups do DS) sob a nova paleta. Fontes (`Fraunces`/`Geologica`/`Red Hat Mono`) e ícones (Material Symbols) carregados do Google Fonts CDN em runtime, como nos mockups — sem auto-hospedar; documentar a dependência de conexão com a internet e o fallback para a stack de fontes do sistema quando offline.
* **Navegação responsiva:** Unificar mobile e tablet (`<1024px`) no padrão hambúrguer + drawer (hoje só existe para tablet), substituindo a bottom nav bar do mobile. Manter `768px` como o breakpoint de layout de conteúdo (grades, cards vs. tabelas) que já é hoje.
* **Redesign de Assets:** Grid de cards (do mockup do DS), chips de filtro por categoria, busca por texto e um novo controle de ordenação (nome / categoria / valor de reposição / validade de garantia / % de vida útil).
* **Redesign das páginas restantes:** Forecast, Maintenance Plans, Supplies, Work Orders, Locations, Service Providers, Budget e Annual Review, uma a uma, sobre os tokens/componentes já portados — cada página como um PR independente.
* **Modo escuro:** Ligar os tokens dark já definidos no DS como tema selecionável, com preferência persistida localmente — só depois de todas as páginas estarem na paleta clara nova.
* **Internacionalização:** Adotar `vue-i18n`; extrair as strings da UI para dicionários `en-US`/`pt-BR` (outros idiomas depois); números/datas/moeda via `Intl`; preferência de idioma persistida localmente (perfil por usuário fica para a Fase 9).
* **Exportação de dados:** `GET /api/exports/sections` e `GET /api/exports`, com seleção de seções (Assets, Maintenance Plans, Supplies, Work Orders, Locations, Service Providers, Budget) e formato — `xlsx` (uma aba por seção, via `openpyxl`), `csv` (um arquivo por seção dentro de um `.zip`, via `csv`/`zipfile` da stdlib) ou `pdf` (seções combinadas num relatório único com o visual do DS, via WeasyPrint). Nova página `/export` no frontend com checklist de seções + seletor de formato.
* **Revisão de acessibilidade:** Auditoria (manual e/ou automatizada) sobre o app já redesenhado, com ajustes — por último, para não auditar duas vezes.


* **Critério de Conclusão:** Nova identidade visual em todas as páginas, incluindo `overdue` e o gráfico de 12 meses do Budget sob a nova paleta; navegação com hambúrguer em mobile e tablet; interface disponível em `en-US` e `pt-BR`; exportação funcional nos três formatos; sem regressão de acessibilidade introduzida pelo redesign.