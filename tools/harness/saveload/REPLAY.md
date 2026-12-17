# PS3 R7 · restauração por reexecução

O controlador mantém uma partida do Demo Disc pausada enquanto outra instância
do RPCS3 reconstrói a partida salva. Cada lançamento tem processo MCP,
identidade, perfil, diretório de trabalho e canal de controle próprios. Os dois
usam o mesmo executável R7, o mesmo jogo, o mesmo cache LLVM privado e as
mesmas configurações. A entrada de controle é digital na porta zero.

## Resultados no servidor

A [execução medida](replay-result.json) fez quatro restaurações válidas a partir
de três arquivos gravados no disco em memória do contêiner. Os tempos incluem
a nova partida, a reexecução, a leitura da máquina reconstruída e a confirmação
do encerramento da anterior. A primeira compilação de LLVM ficou fora da medida.

| Ponto | Quadro | Arquivo | Tempo para restaurar | Conferência após mais 10 quadros |
| --- | ---: | ---: | ---: | --- |
| Cube Test | 260 | 1.037 bytes | 28,468 s | F270 igual |
| Inicialização | 1 | 937 bytes | 8,564 s | F11 igual |
| Menu | 125 | 966 bytes | 17,587 s | F135 igual |
| Cube Test novamente | 260 | 1.037 bytes | 29,125 s | F270 igual |

Cada observação confere a PPU exposta pelo adaptador, o tempo do convidado,
o mapa e o conteúdo de todas as páginas legíveis cobertas pela
[coleta R7](../restart/README.md), inclusive os 234 MiB do armazenamento de
vídeo. A verificação do programa exige o código do Demo Disc. Na cena,
confere também o acesso de Update ao relógio do jogo. A comparação da
continuação usa o ponto após o avanço conjunto de dez quadros.

Ao salvar, duas varreduras na mesma pausa precisam coincidir. O arquivo
contém identificação da build, do perfil e do conteúdo, entradas e hashes
da observação final. O chamador guarda separadamente o SHA-256 do arquivo.
Somente sequências fechadas de `step` e `tap` até 5.000 quadros são aceitas.
O perfil de teste limita as leituras integrais a oito por fase e instância.

A execução rejeitou um arquivo truncado e outro com conteúdo incompatível
antes de abrir uma nova partida. Um terceiro arquivo tinha checksum válido
e previa uma RAM diferente. Só a partida candidata foi descartada. Uma
nova leitura confirmou que a original continuou intacta em F270. O ensaio
encerrou todas as seis instâncias, incluindo a que falhou na comparação.

## Reproduzir

Use a instalação privada [R7](../runtime/README.md) e a receita de
[reexecução](../restart/README.md). O lançador usa os slots 6 e 7, um
contêiner sem rede, dois processos de jogo no máximo, orçamento de 24 GiB
e um Xvfb privativo. O servidor precisa ter 28 GiB disponíveis na partida.
O arquivo de resultado sai em `report.json` no diretório informado pelo
lançador. As varreduras, os checkpoints de ensaio e o cache temporário
somem ao fechar o contêiner. A revisão local só valida o resumo redigido.

```powershell
py -3.11 -B tools/harness/saveload/launch_replay.py
py -3.11 -B tools/harness/saveload/launch_replay.py --timeline
py -3.11 -B tools/harness/saveload/review_replay.py tools/harness/saveload/replay-result.json
py -3.11 -B tools/harness/saveload/review_replay.py tools/harness/saveload/timeline-result.json
py -3.11 -B -m unittest discover -s tools/harness/saveload
```

A API Python `Controller.save(phase)` devolve bytes, SHA-256 e observação.
`Controller.load(data, receipt)` exige o hash obtido na gravação. Os
comandos só podem ser enviados por `control.active.move(...)`. Para
edição local de Tick e entrada persistente, veja o [monitor de Code](../local/README.md).
Os dois formatos pertencem a pacotes de jogo e níveis de observação distintos.

## Timeline

O [ensaio de oito saltos](timeline-result.json) registrou F1, F125, F159,
F260 e F280 do caminho para o cubo. Um salto para F127, entre o segundo
e o terceiro quadro de Cross, restaurou F125 e executou os dois quadros
seguintes. A continuação completou a pressão e repetiu as observações de
F159 e F260. Repetir o destino F260 no mesmo processo verificou novamente
o estado sem avançar. O ramo alternativo ficou no menu a partir de F125.
Os dois caminhos chegaram a F260 com RAM e vídeo diferentes. O último
salto recuperou o F280 original e o jogo avançou a F281.

A API aceita qualquer quadro entre o primeiro ponto e o fim da gravação.
Se os comandos executados são um prefixo do destino, avança o guest atual.
Para voltar ou trocar de ramo, reconstrói o último ponto gravado anterior
ou igual ao destino e completa a entrada restante. Em F127 o ensaio
conferiu o número do quadro e o prefixo de entrada. A comparação de toda
a memória usa os pontos gravados. Os oito saltos levaram de 2,75 a
29,02 segundos, incluindo a releitura dos estados relevantes.

## Rota personalizada

Cada argumento `-c` acrescenta um comando literal à mesma execução privada.
O exemplo salva o menu, abre a cena pelo caminho gravado, interrompe e
completa uma pressão de Cross, restaura o menu e lê novamente o estado.

```powershell
py -3.11 -B tools/harness/saveload/launch_replay.py `
  -c "step 125" -c "save base menu" -c "record main menu" `
  -c "append main menu tap cross 4 30" -c "append main scene tap cross 4 97" `
  -c "seek main 127" -c "seek main 260" -c "load base" -c "sample menu"
```

| Comando | Efeito |
| --- | --- |
| `step N`, `tap cross+right 4 30` | Avança N quadros ou envia um acorde e solta |
| `sample FASE` | Compara a leitura da VM com o mapa e a identidade do jogo |
| `save NOME FASE`, `load NOME` | Salva e restaura no mesmo roteiro, inclusive em outro processo |
| `persist NOME FASE` | Faz o mesmo que `save` e mantém o roteiro e os hashes no servidor para abrir em outra execução |
| `record RAMO FASE` | Inicia um ramo no quadro atual, preservando os anteriores |
| `append RAMO FASE step N` | Avança e grava um ponto na ponta do ramo. Também aceita `tap` |
| `seek RAMO QUADRO` | Visita a posição indicada no ramo |

As fases `boot`, `menu` e `scene` indicam a observação solicitada no destino.
Somente `scene` exige o evento da PPU específico do Cube Test. Os nomes
aceitam até 32 letras ASCII, números, traços ou sublinhados. O roteiro
tem limite de 48 comandos, fica sujeito ao orçamento de leituras por
fase e mantém os checkpoints em memória por padrão. O servidor
guarda um resumo dos comandos, quadros e hashes no diretório da rodada.

## Retomar depois de fechar o contêiner

Anote o identificador `ps3-debug-…` da primeira linha e o SHA-256 que
aparece em `persisted`. Esse SHA identifica o checkpoint, separado dos
hashes da receita e do relatório final. Use os dois valores como
`$run` e `$sha` na segunda chamada.

```powershell
py -3.11 -B tools/harness/saveload/launch_replay.py -c "step 125" -c "tap cross 4 30" -c "tap cross 4 30" -c "step 67" -c "persist base scene" -c "step 10" -c "sample scene"
py -3.11 -B tools/harness/saveload/launch_replay.py --restore $run $sha -c "sample scene" -c "step 10" -c "sample scene"
```

Cada ponto persistente fica em `<rodada>/<sha>.checkpoint` no servidor,
com limite de 1 MiB. A próxima execução monta somente esse arquivo para
leitura e verifica o digest fora e dentro do contêiner. O controlador
confere o vínculo com o conteúdo, o perfil, os executáveis e os hashes
de estado antes de substituir a partida. O arquivo contém as entradas,
a identificação do ambiente e os resumos de estado. Nenhuma página de
memória é transferida ao PC. O digest exige uma origem de confiança.
Ao receber `--restore`, o primeiro comando é executado a partir do
quadro recuperado.

O [recibo de duas execuções independentes](reopen-result.json) registra
o teste acima no servidor com LLVM. O arquivo de 1.002 bytes da rodada
`ps3-debug-f5f8de0e5f76` foi reaberto em `ps3-debug-0a5a8ecdeeb0`.
Os resumos de PPU, mapa, 17.129.472 bytes de VM, 245.366.784 bytes de
vídeo e relógio coincidiram em F260 e F270. Os dois comandos completos,
incluindo preparo do ambiente e compilação a frio, levaram 234,42 s e
242,91 s. São partidas com entradas diferentes da medição anterior, que
avançava dez quadros depois de salvar no menu antes de pressionar Cross.
Compare somente percursos idênticos.

Use `python3 -B check_reopen.py PRIMEIRO/report.json SEGUNDO/report.json`
no servidor com os dois relatórios dessa sequência. O revisor exige
o vínculo com o checkpoint e compara também os dez quadros posteriores
pelo estado no ponto final. O perfil opcional `--interpreter` usa um
decoder separado nas duas chamadas. A configuração observada deve
coincidir com a escolhida e a carga entre perfis distintos é recusada.
O teste remoto desse perfil ainda está pendente.

## Limites

O controlador troca a instância ativa depois da comparação. O identificador de
lançamento e o PID mudam. O arquivo não contém uma cópia do kernel, SPUs,
RSX, recursos do sistema de arquivos ou dispositivos externos. A reexecução
não atende a partidas livres com relógio do host, áudio, efeitos externos
ou escritas arbitrárias. As chamadas MCP nativas `save_state` e `load_state`
permanecem indisponíveis nesse adaptador. O teste é de desenvolvimento e
continua com `qualification=false`.
