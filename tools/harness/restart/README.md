# Replay do Demo Disc no RPCS3 R7

O [relatório reduzido](r7-result.json) registra quatro partidas do mesmo
Demo Disc da [prova de Frames](../frames/README.md). Cada partida usou
uma nova instância do RPCS3, um processo MCP e um perfil de máquina próprios.
O cache LLVM em memória foi o único cache de execução reaproveitado.

| Partida | Entradas após F125 | F1 e F125 | F260 e F280 |
| --- | --- | --- | --- |
| reference | Dois Cross de 4 quadros, com 30 soltos após cada um | Referência | Cube Test |
| split | Cada pressão dividida em 2 + 2, sem avanço solto entre as partes | Igual | Igual |
| menu | Somente avanço sem botões | Igual | PPU, RAM e vídeo diferentes |
| repeat | Mesma sequência de reference | Igual | Igual |

Cada uma das 16 observações cobriu 17.129.472 bytes de memória de convidado
e 245.366.784 bytes do armazenamento de vídeo da VM. O capturador verificou
os mapas de páginas, os aliases e as guardas, releu o fluxo de cada região
e comparou os 32 GPRs expostos da PPU, PC, LR, CTR, thread e ticks de 80 MHz.
A verificação de Cube Test também examinou o evento de Update da cena e a
instrução que leu o tempo do jogo. Os snapshots permaneceram em tmpfs no
servidor durante o ensaio. Apenas o resumo de hashes sobrevive ao contêiner.

## Reprodução

Na raiz de helengine-ps3, com a [instalação R7](../runtime/README.md)
e o coletor privado de manifesto `55e1c6214be5` disponíveis, o primeiro
comando prepara uma receita separada e inicia o diagnóstico sem áudio e
sem gravação no servidor privado. Os outros dois comandos são locais e
podem ser executados independentemente.

```powershell
py -3.11 -B tools/harness/restart/launch_repeat.py
py -3.11 -B tools/harness/restart/review.py tools/harness/restart/r7-result.json
py -3.11 -B -m unittest discover -s tools/harness/restart
```

O teste fixa o hash do manifesto da receita, o hash do resumo medido e o
tamanho da memória consultada. A revisão local recalcula as diferenças
entre os resumos. Ela não reconstrói as leituras originais a partir dos hashes.

O teste usa a build do Cube Test no servidor. O monitor local com a cena
Code usa outro executável e verifica os registradores, o PNG e campos do
jogo nos pontos gravados. A igualdade em quatro instantes não prova que o
estado oculto do kernel, das SPUs ou do renderizador coincide em qualquer
quadro. Falta SaveLoad de máquina completa. Este diagnóstico continua com
`qualification=false`, sem recibo público ou gravação da demonstração.
