# Day trade de ações | laboratório M5

Ações e ETF funcionam apenas em backtest. O executor MT5 é exclusivo para WIN e WDO em demonstração. As carteiras dos ativos são independentes. Os resultados não podem ser somados como se usassem os mesmos R$ 10 mil.

## Reproduzir com a XP

Com o MT5 aberto no Windows e símbolos confirmados na corretora, instale as dependências e execute na raiz.

```powershell
python -m pip install -r requirements.txt
python exportar_dados.py --simbolo PETR4 VALE3 ITUB4 BOVA11 --periodo M5 --dias 1826
python comparar_acoes.py dados/acoes --saida resultados/base
python comparar_acoes.py dados/acoes --ticks 2 --corretagem 2.90 --saida resultados/estresse
python -m unittest discover
```

O servidor pode retornar menos dados. Confira horários com o terminal e compare primeiro e último dia, calendário, ajustes e lacunas. O coletor interpreta timestamps em UTC e converte M1/M5 para Brasília. Usa volume de ticks e conserva real_volume. Arquiva versões mensais por conteúdo em lotes e atualiza o CSV por símbolo. Preserva CSV legado sem identificação à parte, sem anexá-lo à nova série. Não execute duas coletas simultâneas do mesmo símbolo. Para séries contínuas de futuros, prefira contratos individuais e valide a rolagem antes de unir preços. Use arquivos separados do WIN para pesquisa anterior a julho de 2026, holdout e bloco posterior a 11/08/2026. O registro de rodada única é local por instalação em dados/reservas. Após aprovação formal documentada do bloco, registre a autorização em bloco.aprovado antes do holdout. Os controles locais não substituem custódia independente.

## Hipótese exploratória

CSV M5 por ticker com datetime em Brasília (início da barra), open, high, low, close e volume. Intervalo regular escolhido de 10h10 até a barra das 16h30. Exige as 77 barras positivas em volume, sem preencher dados ausentes, nos quatro ativos. Esta seleção depende da qualidade do dia inteiro e pode introduzir viés. A amostra não representa todos os pregões. Um rompimento de alta por dia, sem venda a descoberto. Após 6 barras, primeiro fechamento acima da máxima dessa faixa até 15h. Entrada na abertura seguinte. Stop de 0,5% arredondado para cima em centavos e alvo de duas vezes a distância. Em conflito, prevalece o stop. O alvo exige preço acima dele. Zera na abertura das 16h30. Os eventos posteriores à entrada são aproximados por OHLC, sem fila ou simulação do livro.

Capital de R$ 10 mil por ativo, lotes simulados de 100 ações ou uma cota de ETF, sem alavancagem, risco planejado limitado a 1% antes de gaps. A restrição de caixa resulta em exposições diferentes. Custo hipotético de 0,023% por lado sobre o financeiro, sem IR. A base simula corretagem zero e piora de R$ 0,01 na entrada e saída a mercado. O estresse simula R$ 2,90 por ordem e R$ 0,02 de piora em cada execução a mercado. Ordem limite no alvo sem piora. Use a nota de corretagem para calibrar.

## Leitura de 19/12/2026

Fonte pública Yahoo Finance, endpoint chart de cada ticker .SA com interval=5m e range=60d. Sessões disponíveis de 23/09 a 18/12/2026. Das 60 datas, sobraram 39 comuns de 25/09 a 18/12. O exemplo com dados da XP não reproduz necessariamente o mesmo universo. Nenhuma cotação é redistribuída.

| Ativo | Ganhos/entradas | Resultado base (R$) | Queda máxima (R$) | Estresse (R$) |
|---|---:|---:|---:|---:|
| PETR4 | 10/24 | 40,02 | 192,48 | −96,90 |
| VALE3 | 7/19 | −1,04 | 115,26 | −129,24 |
| ITUB4 | 8/22 | −177,53 | 281,45 | −355,15 |
| BOVA11 | 5/23 | −601,68 | 634,63 | −743,09 |

A queda considera apenas operações encerradas. BOVA11 é referência de bolsa à vista e não representa o contrato WIN. A simulação não conclui superioridade em relação aos futuros. Cada ativo teve menos de 25 operações. O arquivo sensibilidade.csv mostra percentis de 10 mil reamostragens circulares pareadas em blocos de cinco pregões, semente 42, sem redimensionar posições. Colunas dif são diferenças contra BOVA11. A faixa central de 95% para PETR4 vai de −R$ 317,19 a R$ 382,60. Trata-se de sensibilidade desta amostra, sem previsão de ganhos.

## Critério de continuidade

Manter somente em pesquisa. Congelar parâmetros antes de obter dados novos e medir novamente com custos efetivos e datas fora da seleção. Reavaliar com pelo menos 100 operações por ativo, fator acima de 1,3, expectativa positiva e estabilidade temporal. A execução por observação de preço do MT5 diverge de uma simulação por OHLC e requer teste separado.
