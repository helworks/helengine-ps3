# PS3 em Docker local

Use somente no PC privado. O Docker Desktop precisa estar no modo de
contêineres Linux x86-64 e ter memória suficiente para a sessão de 8 GiB.
A compilação do jogador e dos shaders continua no SDK do projeto.
O runtime utiliza a imagem de execução da prova R4.

## Paradas condicionais

Na raiz do repositório, com o par de Code preparado, execute

```powershell
py -3.11 -B -m tools.harness.local.monitor -c code -c 'tick 100' -c 'until result ge 313 8' -c scene -c 'mark condition' -c 'until tick eq 20 2' -c 'goto condition'
```

`until CAMPO COMPARAÇÃO VALOR LIMITE` testa a posição atual e avança um quadro
por vez até encontrar a condição ou esgotar o limite de 1 a 5.000 quadros.
Aceita `eq ne lt le gt ge` e valores sem sinal em decimal ou com prefixo
`0x`. Campos de Code incluem `tick` e `result` (32 bits) com conferência do
HUD. Para consultar a PPU use `cpu.pc`, `cpu.lr`, `cpu.ctr` ou `cpu.r0` a
`cpu.r31`. A amostragem ocorre na fronteira de quadro. Uma passagem pelo
endereço no meio do quadro pode ficar invisível.

No interpretador local, a build A parou em F194, Tick 101. O resultado
atingiu 313 em F197, após três passos em 394 ms. O PC observado era 3192940.
O limite seguinte retornou `hit=false` e Tick 106 em F199. A restauração
de F197 em 17,66 s conferiu novamente o estado da cena e os registradores.
O próximo passo encontrou Tick 105 em F198. As consultas `scene` e `menu`
preservam agora a cópia dos registradores usada na comparação da marca.

## Depurar a cena Code

Depois da preparação abaixo e da [compilação do par A/B](../iteration/README.md),
execute na raiz do repositório. O modo padrão usa o interpretador estático.
A janela, o áudio e o acesso à rede externa ficam desativados.

```powershell
py -3.11 -B -m tools.harness.local.monitor
```

O primeiro JSON confirma a build A no quadro 1. Digite um comando por linha.
Esta sequência abre Code pelo menu, observa o Tick por seis quadros, compara
dois pontos e repete as mesmas entradas com o ganho 5 da build B.

```text
code
trace 6
inspect 194
diff 194 199
mark original
compare B
goto original
quit
```

Também é possível passar os comandos com `-c code -c "trace 6" -c "diff 194 199"`.
O modo em lote falha no primeiro erro. Para executar o controle integrado use
`py -3.11 -B -m tools.harness.local.check_monitor`. Ele executa várias partidas.
Com `--pad`, o teste percorre os 16 botões e uma combinação após abrir Code.
Em 35 paradas, confere os campos reais de HarnessState com um cálculo
independente de Tick, Held, Seen, Released e Digest. Cada botão fica
pressionado dois quadros e solto por três. No ensaio até F278, o jogo
terminou com Tick 117, Held 0, Seen e Released iguais a 0xffff e Digest
3357706938. Em outra partida, as mesmas entradas reproduziram os registros
e imagens em cada parada e o estado final do controle. O teste não mede
o instante de leitura do controle dentro de um quadro.

Com `--edit`, o teste altera somente o Tick da cena Code. Uma escrita de
100 seguida de um Update produziu Tick 101 e resultado 304 em A, 506 em B.
O teste também confere a volta de 0xffffffff para zero e a reprodução das
edições em uma nova partida. Essa operação modifica um campo da cena para
diagnóstico. Não a use como evidência de uma partida sem intervenção.

| Comando | Resultado |
| --- | --- |
| `state`, `regs`, `symbols` | Última observação, registradores da PPU e regiões ligadas ao ELF |
| `menu`, `scene` | Segue os ponteiros do componente ativo. Na cena Code confere Tick, ganho, resultado e texto do HUD |
| `step 10`, `tap cross 4 30` | Dez quadros ou quatro com Cross e trinta solto. Cada comando termina pausado |
| `buttons`, `tap right+cross 2 3` | Lista os 16 botões digitais do controle virtual e envia uma combinação pela porta zero |
| `pad` | Confere as instruções dos getters no ELF e na VM, depois lê os campos do controle na cena Code |
| `tick 100` | Confere a cena, escreve o inteiro sem sinal em big-endian, relê os quatro bytes, verifica os registradores e avança um quadro |
| `read ENDEREÇO 4`, `watch ENDEREÇO 4 120` | Lê quatro bytes ou para no primeiro quadro em que mudarem, em até 120 quadros. Use o valor de `tickAddress` de `scene`, em decimal ou hexadecimal |
| `trace 6` | Grava seis observações consecutivas da cena Code, com CPU, HUD e imagem |
| `inspect 195`, `diff 195 199`, `png 195` | Lê o histórico da rota atual sem mover o jogo. O PNG interno vem em base64, com cache de 64 MiB para todas as rotas |
| `mark base`, `marks`, `goto base` | Guarda um ponto nomeado em memória, lista pontos e retorna ao ramo guardado |
| `back 2`, `seek 127`, `replay` | Reposiciona o jogo real ou repete a rota até o quadro atual |
| `export caso1`, `play caso1` | Grava ou reproduz o prefixo de entradas em `HELWORKS_SWEET_TEMP/ps3-caso1.json` |
| `start A`, `start B`, `compare B` | Reinicia uma build ou repete a rota na outra e compara o relógio, o Tick, o resultado e a imagem de Code |

### Limites do histórico

O monitor compara o SHA-256 do PNG e todos os registradores expostos da PPU
nos pontos gravados. As leituras de cena também conferem os campos do jogo.
`step 10` grava apenas o destino. Para inspecionar cada quadro use `trace`.
O watch observa as fronteiras dos quadros e pode perder uma escrita já desfeita
na mesma atualização. Os arquivos de entrada contêm comandos e hashes,
sem cópia da memória. Uma rota com edições de Tick inclui os valores pedidos.
A reprodução resolve novamente o campo na cena ativa. O arquivo não pode
especificar um endereço de escrita. O checksum detecta corrupção acidental. Reproduza
apenas arquivos próprios e com o mesmo decoder, conteúdo e executável.

Um salto para trás reinicia o RPCS3 e reproduz as entradas até o destino.
Um salto para frente na mesma rota usa a sessão atual. Uma nova entrada
após o salto cria outro ramo. Guarde o anterior com `mark` antes de editar.
O replay pode passar por uma posição sem amostra. Nesse caso a comparação
só volta a ocorrer no próximo ponto com evidência. Uma divergência invalida
o cursor. Use `start A` ou `start B` para recuperar o controle.

Os tempos de consulta ao histórico e os de reposicionamento do guest são
independentes. Na execução de desenvolvimento com compilações concorrentes,
consultar F195 e comparar F195 com F200 levou menos de 1 ms por comando.
Gravar seis quadros levou 2,44 s. Voltar de F200 para F127 levou 119 s.
O monitor não implementa um snapshot completo de SPU, RSX, kernel e RAM.
A validação das seis provas públicas continua separada.

## Dois ramos vivos de Code

Use `--fork A` ou `--fork B` para abrir a mesma build em duas instâncias
do interpretador. Os comandos começam sincronizados. Após `fork`, só o
ramo selecionado avança. `use 1` e `use 2` conferem o estado da instância
de destino antes de entregar o controle. Cada resposta informa os dois
quadros, resultados, hashes e máscaras de botão. A linha do ramo em espera
mostra a última leitura conferida. Digite `quit` para fechar ambos.

```powershell
py -3.11 -B -m tools.harness.local.pair --fork B -c "until tick eq 34 3" -c fork -c "tap left 2 1" -c "use 2" -c "tap right 2 1" -c "use 1" -c "tick 100" -c "use 2"
```

O modo aceita `step`, `tap`, `tick`, `trace`, `until` e `state`. Os dois
processos precisam reproduzir os mesmos controles, PPU, HUD e imagem antes
da divisão. Se a conferência falhar, a sessão termina. Cada ramo mantém
a posição onde parou. Não há snapshot da máquina ou retorno automático
à origem. Para salvar um roteiro para outra sessão, use o monitor.

| Ensaio | Abertura | Até Code após abrir | Mediana de 12 trocas | Máximo |
| --- | ---: | ---: | ---: | ---: |
| A, abertura sequencial anterior | 39,02 s | 36,21 s | 95 ms | 202 ms |
| B, abertura paralela atual | 11,81 s | 32,34 s | 385 ms | 999 ms |

São execuções distintas sob carga variável. Em A, os dois resultados
no quadro 197 foram 313 e 16 após editar um único ramo. Em B, os dois
controles chegaram ao quadro 198 com resultado 186 e imagens diferentes.
O jogo registrou e soltou as máscaras acumuladas 4097 e 8193 para esquerda
e direita, respectivamente, incluindo o Cross anterior. A edição do ramo 1
produziu 506 no quadro 199 e o ramo 2 permaneceu no quadro 198.

## Duas builds em paralelo

Para comparar rapidamente os dois ganhos já compilados, mantenha dois
contêineres independentes abertos. Cada um tem limite de duas CPUs e
8 GiB. Use `pair` sem argumentos para enviar comandos pela entrada padrão.
Cada resposta inclui o quadro, a atualização da cena, os dois resultados,
os hashes das imagens, a observação do controle e o tempo em segundos.

```powershell
py -3.11 -B -m tools.harness.local.pair -c "tick 100" -c "step 1" -c "tap cross 2 3"
```

O monitor paralelo percorre o menu nos dois jogos e confere a PPU,
o HUD e o estado do controle. Aceita `step`, `tap`, `tick`, `trace`,
`state`, `mark`, `goto`, `back` e `seek` enquanto os destinos estiverem
na cena Code. Uma divergência de relógio, Tick ou entrada interrompe o par.

Na medição local, abrir os ambientes levou 9,81 s e chegar a Code nos dois
jogos levou mais 17,18 s. Em seguida, doze comandos `tick` levaram 235 ms
na mediana e 279 ms no máximo, incluindo a edição, o avanço de um quadro
nas duas instâncias e a conferência. A sequência foi 100, 42, 96, 0, 10,
555, 73, 97, 2, 17, 98 e 100. O ganho 3 e o ganho 5 já estavam compilados.
Para medir a geração de código e o vínculo, use o [ensaio de C#](../iteration/README.md).

## Preparação

Na raiz de `helengine-ps3`, reserve uma pasta individual no Sweet Storage,
verifique a concessão e configure HELWORKS_SWEET_TEMP, TEMP, TMP e TMPDIR
com esse caminho. O usuário local precisa ter acesso SSH ao servidor privado.
Os comandos usam Python 3.11.

```powershell
py -3.11 -B tools/harness/local/ps3_stage.py --image --private
py -3.11 -B tools/harness/local/launch.py --check
```

O preparador consulta a imagem pelo SHA completo e, se faltar, importa
a saída de `docker image save` por SSH sem registry ou tags. A imagem OCI
`43031fd895a2` ocupa aproximadamente 1,3 GB descompactada. Ela fica sem
tag e pode ser removida por limpezas de imagens não utilizadas. A cópia
do servidor contém somente os arquivos necessários de execução e os
três marcadores exigidos por find_repo_root. Esses marcadores são scripts
de outras plataformas. O launcher de PS3 não os executa.

Os arquivos duráveis privados do preparo no PC fora do Docker são
`builds/helengine-ps3/ps3/harness/runtime/private.tar` (280.494.080 bytes)
e `markers.tar` (71.680 bytes). O primeiro contém o firmware instalado,
RPCS3 R4, emucap-mcp, o adaptador e metadados. Não publique, distribua ou
adicione esses arquivos ao Git. O jogo vem da pasta de iteração local.
As impressões SHA-256 ficam em `ps3_stage.py` e `private.sh`.
Após a validação, descarte apenas a reserva individual do preparo.

O comando `--check` verifica os arquivos dentro do contêiner, resolve as
bibliotecas do RPCS3 com o carregador dinâmico e executa initialize e
bootstrap do MCP. Ele não inicia Xvfb, RPCS3 ou um jogo.

## Iteração

O exemplo usa `tools/harness/local` no caminho de importação e a pasta
`native` como raiz dos pacotes. O SDK produz cada SELF com sua própria
árvore irmã `USRDIR/content`. Termine de publicar os arquivos antes de
pedir o boot. Não modifique o pacote até concluir stop.

```python
from pathlib import Path
from hashlib import sha256
from launch import session

native = Path('../builds/helengine-ps3/ps3/harness/iteration/native')
with session(native) as client:
    for slot in ('00', '01'):
        boot = client.call('launch', {'content_path': f'/game/{slot}/helengine_ps3.fake.self'})
        result = client.call('step', {'count': 1}, timeout=900)
        print(boot['launch_id'], result['frame'], sha256(client.frame(expected=1)).hexdigest())
        client.stop()
```

O cliente inicializa o MCP uma vez, retorna o objeto estruturado de cada
chamada e levanta exceção em erro. O método `frame()` devolve bytes PNG
do framebuffer interno do jogo, sem arquivo ou captura do desktop. O SHA
é do PNG completo. O teste de boot explícito usa o mesmo fluxo.

```powershell
py -3.11 -B tools/harness/local/launch.py --smoke ../builds/helengine-ps3/ps3/harness/iteration/native --versions 00 01
```

A sessão inicia um Xvfb interno sem TCP, com renderização por software,
áudio Null, sem placa gráfica ou dispositivo de som exposto, rede externa
desligada e sistema raiz somente leitura. Os arquivos do jogo ficam
montados em `/game` somente para leitura. A imagem não recebe montagem
do desktop, socket do Docker ou diretório de usuário. A geração abre
congelada. A parada encerra o processo RPCS3. O cache LLVM, o perfil
de execução e os arquivos descompactados vivem na memória temporária do
contêiner e desaparecem quando a sessão termina. Não há transmissão ao vivo.

## Validação local

O teste `--versions 00 00` iniciou duas gerações distintas no mesmo
contêiner com o SELF `90ed82b5689f5d1d568a141049431f97e765c5df8b1fbe3a2d15c5742c55f756`.
Ambas pararam em F1 e devolveram o PNG
`00e0f68af7692f73a2e439104308c7f1fca738730efd715b4c975a2856e93781`.
O cliente validou a origem congelada, as dimensões, a contagem de bytes,
o SHA e a conclusão do stop. A primeira compilação LLVM levou cerca de
cinco minutos neste PC. O segundo boot levou menos de um minuto com o
cache ativo. Esses tempos aproximados não medem o desempenho da cena.
Este teste cobriu o A duas vezes. O teste seguinte cobre a troca A/B.

## Rota Code de desenvolvimento

Para iteração rápida use `session(native, development=True, decoder='interpreter')`.
O perfil seleciona Interpreter (static) para PPU e não persiste o cache.
O perfil padrão `session(native)` preserva LLVM com cache descartável.
Não use os perfis de desenvolvimento em provas.

O modo `session(native, development=True)` usa LLVM com cache entre
contêineres. Ele mantém gerações em `runtime/dev-llvm`, com exclusão
mútua no Windows e manifesto SHA-256 dos arquivos ao encerrar sem erros.
Ambos os modos de desenvolvimento exigem a pasta original
`iteration/native`, os SELF 00 e 01 conferidos em dev_cache.py e o
conteúdo correspondente. O manifesto também vincula imagem e runtime.
Mantenha o diretório privado. Cada execução usa uma cópia em uma reserva
Sweet Storage exclusiva. O manifesto só muda depois da parada bem-sucedida.
Uma entrada listada ausente ou alterada interrompe o lançamento. Arquivos
extras de uma execução interrompida ficam fora da montagem.

```powershell
py -3.11 -B tools/harness/local/route.py interpreter 00 01 00
py -3.11 -B tools/harness/local/route.py llvm 00
```

O diagnóstico observa F1 e F125, envia Cross duas vezes (4 quadros
pressionado e 30 solto por vez) e valida o Code em F260 e F280 usando
`witness.ppu.Binding`. Os tempos em segundos abaixo vão do pedido de boot
até o PNG de cada quadro, sem o preparo do contêiner. São amostras locais
em duas CPUs, sujeitas à carga do PC.

| Perfil do A | F1 | F125 | F260 | F280 |
| --- | ---: | ---: | ---: | ---: |
| LLVM, cache vazio | 290,656 | — | — | — |
| LLVM, outro contêiner com cache | 17,313 | 22,344 | 25,594 | 26,157 |
| Interpretador, outro contêiner | 13,140 | 18,187 | 21,297 | 21,719 |

Na sequência independente A/B/A, o interpretador alcançou F280 em
16,844 / 17,141 / 22,157 segundos. Os hashes PNG do A coincidiram nos
quatro pontos com os do LLVM. Em F260 e F280 as leituras do HUD mostraram
Tick 99 e 119, resultados 298 e 358 para A e 496 e 596 para B.
