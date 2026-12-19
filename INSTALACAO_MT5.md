# Implantação no MetaTrader 5 — modo simulação (conta demo)

## Passo a passo (Windows)

1. **Corretora**: abra conta numa corretora com MT5 para B3 e solicite a
   **conta demo** do MT5 (na Clear a demo custa R$ 9,90/mês; na Genial o MT5
   entra no pacote com corretagem zero via RLP — confirme condições vigentes).
2. **Instale o terminal MT5** da corretora e faça login na **conta DEMO**.
3. **Python** (3.10+, 64 bits) e dependências:

   ```powershell
   cd C:\Users\aoc\OneDrive\Documents\Projetos\trader\robo-minicontratos
   pip install -r requirements.txt
   ```

4. **Adicione os símbolos** no Market Watch do MT5: o contrato vigente de
   WIN (ex.: WINV26) e WDO (ex.: WDOU26). Símbolos variam por corretora.
Substitua CONTRATO pelo ticker vigente completo, verificado na conta demo.

5. **Primeiro rode em dry-run** (nem na demo envia ordem — só loga o que faria):

   ```powershell
   python executor_mt5.py --ativo WIN --simbolo CONTRATO --dry-run
   ```

   Acompanhe o `executor_mt5.log` durante um pregão inteiro. Conferiu que os
   ranges, gatilhos, stops e horários batem com o gráfico? Então:
6. **Simulação de verdade na conta demo**:

   ```powershell
   python executor_mt5.py --ativo WIN --simbolo CONTRATO --demo
   ```

   O executor se recusa a rodar em conta real em todas as modalidades.

## Operação simulada

Use um terminal exclusivo e uma instância por ativo. A faixa é de 09h00 até 09h14 inclusive. Até 12h o programa observa o último preço a cada segundo e envia a mercado somente na demo explícita, no máximo uma intenção por direção. Rejeições também consomem a intenção por segurança. O terminal deve aceitar FOK ou IOC e o símbolo deve informar validade e tick. Liquidez e rolagem precisam ser verificadas pelo operador.

A partir de 17h30 tenta encerrar as posições do robô. O limite diário agrega o Magic do robô na mesma conta. Cada instância cuida somente do seu símbolo. Se a conexão cair ou surgir resposta incerta, a instância encerra com erro. Confira imediatamente posições e ordens diretamente no terminal. Não há garantia de zeragem com terminal indisponível. Não apague .estado durante a sessão.

Compare o log com o replay antes de agendar. Uma amostragem por segundo pode perder movimentos que aparecem no OHLC de um minuto. O ensaio sem envio apenas registra sinais, sem simular o ciclo financeiro da posição. Esta versão requer validação no ambiente da corretora.
