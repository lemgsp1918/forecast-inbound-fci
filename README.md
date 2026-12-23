# forecast-inbound-fci

Capacity & Delivery Forecast (previsão de capacidade e de entregas) do Inbound FCI-IVA: prevê quando cada demanda poderá ser
entregue, pela Estimativa Macro ABAP e pela capacidade do time. https://lemgsp1918.github.io/forecast-inbound-fci/

```
Azure DevOps → rotina do Claude → dados.json (este repositório) → página
```

| Arquivo | Função |
|---|---|
| `index.html` | A página, sem login. Lê `dados.json` ao abrir e em "Atualizar base", e calcula o forecast. |
| `dados.json` | Demandas, calendário, ausências e feriados. Gerado; não edite à mão. |
| `tools/gerar_dados.py` | Converte as leituras do Azure DevOps em `dados.json`. Só usa a biblioteca padrão do Python 3.9+. |
| `tools/forecast.json` | Time, atividades que contam como ABAP, feriados e calendário de reserva. |
| `dasboard.html` | Endereço antigo: redireciona para a página. |

## Regras

- Calendário e capacidade: sprints do time `4TAX-INBOUND-FCI-IVA-PRODUTO Team` e horas por dia da Capacity no Azure DevOps.
- Calendário de reserva: vale só nos dias que nenhuma sprint do Azure DevOps cobre. Sprint cadastrada sem Capacity usa as
  datas do Azure DevOps e `horas_por_dia` da reserva. A coluna `Origem` de `dados.json` diz de onde veio cada sprint.
- Férias: "Days off" da Capacity. Descontam as horas por dia da própria pessoa e são publicadas só como horas, sem nomes.
- Feriados não recebem trabalho e não descontam de novo quem tem folga no mesmo dia. Nas sprints do Azure DevOps eles reduzem a
  capacidade; nas de reserva, as horas já vêm descontadas.
- O repositório é público: clientes viram `[cliente]` e e-mails são removidos. Outros termos a esconder vão em `ocultar`,
  no `entrada.json` (formato no início de `tools/gerar_dados.py`).
- Para testar no computador: `python -m http.server` e abra `http://localhost:8000`.
