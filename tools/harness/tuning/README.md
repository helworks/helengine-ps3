# Ensaios privados de desempenho do RPCS3

O executável de tuning é exclusivo destes ensaios. A receita em `build/`
prepara uma cópia descartável do host com o adaptador R4, as extensões de
memória e mídia e a instrumentação deste diretório. O script
`python3 -B apply.py "$E"` recebe a raiz privada `rpcs3/Emu` e verifica
os cinco arquivos por SHA-256 antes de aplicar as alterações de fontes.
Não execute esse script num checkout de trabalho. Preserve o ID e o hash
do binário de tuning junto do diário do cliente e da captura privada.
A revisão de tuning sempre emite `qualification=false`.

## Parâmetros por processo

O host requer `EMUCAP_RPCS3_DETERMINISTIC=1` e os seis valores abaixo.
Use um caminho absoluto novo para cada arquivo dentro da área privada
de captura. O formato numérico aceita apenas decimal sem sinal ou zeros
à esquerda. Configuração inválida, arquivo já existente, falha de escrita
ou mais de quatro milhões de registros interrompem o ensaio com código 64.

| Variável | Referência | Faixa | Efeito |
|---|---|---|---|
| `HELWORKS_CPU_READ_TICKS` | 80 | 40–320 | Incremento do relógio virtual por leitura de tempo do convidado |
| `HELWORKS_RSX_METHOD_TICKS` | 0 | 0–800 | Custo virtual por palavra de método decodificada no FIFO |
| `HELWORKS_FLIP_HZ` | 60 | 30–120 | Frequência da grade temporal para o próximo flip |
| `HELWORKS_RAM_CUT_MIB` | 0 | 0–64 | MiB subtraídos do novo contêiner de memória de usuário LV2 |
| `HELWORKS_VRAM_CUT_MIB` | 0 | 0–64 | MiB subtraídos da alocação local de 249 MiB nos dois caminhos GCM HLE |
| `HELWORKS_RSX_TRACE` | obrigatório | arquivo novo | Fluxo de texto privado com os valores integrais dos métodos |

A base de tempo permanece em 80 MHz. Cada tick vale 12,5 ns virtuais.
O controle da CPU atua em `mftb`, tempo do sistema e hora atual do
convidado. As esperas preservam a unidade de microssegundos. O flip avança
até o próximo limite estritamente posterior, com um VBlank por flip.
Uma mudança de custo pode caber no mesmo intervalo. Os contadores
registram o trabalho mesmo nesse caso. Este modelo não controla frequência
física do processador, execução de instruções, largura de banda ou frequência
do RSX. Os campos de frequência expostos pelo GCM permanecem intactos.
A instrumentação acrescenta custo ao tempo do host.

O orçamento LV2 usa a base definida pelo SDK e modo de console ao criar
um contêiner. A restauração e a reutilização de contêineres por outro
processo não fazem parte deste ensaio. O orçamento de vídeo afeta a alocação
`vm::falloc` do GCM HLE. O caminho de baixo nível `sys_rsx` usa outro
alocador. Sem registro `V`, uma redução de VRAM não passa na revisão.
Um orçamento menor pode impedir o boot ou o desenho. Registre essas falhas
sem atribuir resultados a quadros ausentes.

## Leitura e comparação

Congele a captura no callback de flip, mantenha o diário e compare execuções
frias com a mesma mídia, comandos e número de flips. Varie um parâmetro por
vez. Defina `TRACE` e `FRAMES` a partir do diário independente. Para a
referência, execute

```sh
python3 -B review.py "$TRACE" --profile 80 0 60 0 0 --frames "$FRAMES"
```

O revisor exige o cabeçalho `H` com versão e perfil, confere os orçamentos
`R` e `V` em bytes e reconta comandos e desenhos por flip. O registro
`C` traz o deslocamento em bytes e a palavra de 32 bits antes da
decodificação, após a otimização do FIFO. Repetições por tentativa
de execução contam novamente. Comandos descartados pelo otimizador e
operações internas do backend ficam de fora. Cada `D` acompanha um incremento
de `m_frame_stats.draw_calls`. O rodapé `F` traz número do flip, buffer,
contagens de comandos e desenhos, leituras cumulativas da CPU e ticks antes
e depois da fronteira. O revisor confere o mínimo de ticks debitados, a
grade exata e o final do arquivo. Compare os hashes dos métodos por quadro
e o histograma de registradores para detectar mudanças no trabalho do RSX.
O SHA-256 do arquivo deve ser preservado externamente para vincular a
coleta. Não publique o fluxo bruto.

Para conferir o relógio por uma segunda fonte, configure também
`EMUCAP_RPCS3_TIME_TRACE` com outro caminho novo no mesmo processo e
acrescente `--time-trace "$CLOCK_TRACE"` à revisão. O revisor confere
os flips e VBlanks consecutivos, o total das três fontes de leitura, os
ticks de cada fronteira e a ordem do relógio do host. O campo
`hostDeltaUs` inclui o tempo congelado entre comandos. Sem essa opção,
`timeTraceSha256` fica nulo e só o fluxo RSX foi verificado.

## Teste isolado

O teste C++ é um programa de host sem SDK, ROM, janela ou emulador.
No WSL, use sua reserva própria Sweet Storage montada em
`/mnt/c/sweet-temp` como `HELWORKS_SWEET_TEMP`. Aponte `E` para uma
cópia privada dos fontes do host contendo o cabeçalho do tempo.

```sh
export TMPDIR="$HELWORKS_SWEET_TEMP"
export HELWORKS_TEST_PROBE="$TMPDIR/probe"
c++ -std=c++20 -Wall -Wextra -Werror -I"$E/.." test_tuning.cpp -o "$HELWORKS_TEST_PROBE"
python3 -B test_tuning.py
```

## Medição privada do Demo Disc

O ensaio usa o binário de tuning, o SELF do menu e o navegador de entrada
de `tools-r5d` montados para leitura. O processo roda no slot 6, CPUs 6 e 7,
sem rede, som, acesso ao desktop ou leitura do framebuffer. O Xvfb fica no
contêiner. Cada execução começa em um estado novo. O lançador atual usa
tmpfs em `/private` e copia apenas diários e resultados para o diretório
privado ao sair. Em caso de erro, descarte a medição mesmo se houver
arquivos parciais. Exija conclusão do lançador com código zero.

Em `tuning/scripts-ID` no servidor, reúna `launch.sh`, `trial.py`,
`review.py`, `compare.py`, `methods.py` e `build/verify.py` (como `verify.py`). Confira
`files.sha256` e passe seu hash, o do recibo e o do executável por fora.
Use um nome novo por coleta dentro de `tuning`. A partir dessa pasta,
com as variáveis correspondentes já conferidas, execute

```sh
bash "$scripts/launch.sh" base "$run" "$build_pin" "$scripts_pin" "$host_pin"
python3 -B "$scripts/compare.py" "$run" "$other_run"
python3 -B "$scripts/methods.py" "$run" "$other_run"
```

O cliente observa a entrada em F0 e os flips 1 e 125, envia duas
confirmações de quatro quadros com 30 quadros de intervalo após cada
pressão, confere F159 e F193 e encerra em F260. A comparação reconstrói
os registros RSX e o relógio, confere o diário e aponta a primeira
diferença nas palavras de comando. O número do flip identifica o ponto
amostrado. Ele não garante que o jogo esteja no mesmo estado em duas
grades temporais diferentes.

Com o relógio independente, a revisão exige que todas as leituras, custos
do FIFO e esperas em microssegundos expliquem exatamente os ticks entre
a fronteira anterior e o instante imediatamente anterior ao próximo flip.
`methods.py` compara argumentos apenas quando a sequência de endereços
coincide quadro a quadro e verifica outra vez o hash do fluxo bruto.

Use `read`, `fifo`, `flip`, `ram` ou `vram` para variar um parâmetro
por vez. A variante `vram` exige uma alocação observada pelo GCM HLE.
Os perfis de mídia são `bd-read`, `bd-seek`, `hdd-read`, `hdd-write`,
`bd-capacity` e `bypass`. O perfil `combined-lv2` varia os quatro
primeiros parâmetros de processamento e memória junto aos fatores de
mídia. O perfil `combined` inclui também a redução da VRAM. Um ensaio
combinado verifica a aplicação simultânea dos controles. Para atribuir
uma mudança de comportamento a um deles, repita com esse fator isolado.

## Observações de 16 de dezembro de 2026

O Demo Disc percorreu o roteiro de 260 flips com o host
`ps3tune-6b1f8192f3f2@rpcs3-2d103407f871`. A referência usou armazenamento
direto e as duas variações usaram tmpfs. Não compare os tempos de parede. Os
resultados abaixo se referem ao relógio virtual e aos comandos internos.

| Medição | base-r1 | combined-lv2-r3 |
|---|---:|---:|
| Leituras de tempo | 6.957 | 6.957 |
| Ticks por leitura | 80 | 160 |
| Métodos do FIFO | 493.683 | 493.683 |
| Ticks por método | 0 | 80 |
| Ticks cobrados pelo FIFO | 0 | 39.494.640 |
| Chamadas de desenho | 2.451 | 2.451 |
| Contêiner de usuário LV2 (MiB) | 209 | 193 |
| Grade de flip (Hz) | 60 | 90 |
| Ticks após F260 | 346.666.667 | 231.111.112 |

A sequência de endereços coincidiu. Nos 97 flips de F164 a F260 mudaram
694 argumentos, dos quais 679 em `NV4097_SET_TRANSFORM_CONSTANT` (0x1f00)
e 15 em `NV4097_DRAW_INDEX_ARRAY` (0x1824). Os nomes correspondem aos
deslocamentos em bytes de `RSX/gcm_enums.h` no RPCS3 usado no ensaio.

O controle `flip-r4` manteve a configuração de referência e mudou apenas
a grade para 90 Hz. Fechou em 231.111.112 ticks, com as mesmas quantidades
de leituras, métodos e chamadas de desenho. As 15 mudanças em
`DRAW_INDEX_ARRAY` coincidiram com as da variação combinada. Entre as
duas execuções a 90 Hz, ainda diferiram 679 valores de constantes de
transformação. Só a frequência de flip não explica todas as diferenças.
As esperas e cobranças virtuais fecharam o balanço exato dos 780 flips.

A raiz declarada continha 192 arquivos e 58.228.772 bytes lógicos. O
limite do pacote passou de 49.999.998.976 para 100.000.000.000 bytes.
Os quatro fatores de mídia passaram de 1× para 4×. As duas execuções
registraram zero transferências e zero buscas nos canais monitorados.
O caminho do conteúdo do SELF em `Ps3ContentStreamSource.cpp` usa
`/app_home`, fora dos pontos de medição de BD e HDD. A taxa desses
dispositivos segue sem comprovação no jogo. O GCM HLE também não registrou
alocação de vídeo neste roteiro. A redução de VRAM foi testada apenas
no programa isolado de host.

Os diários permanecem no diretório privado de tuning. Confira os
SHA-256 dos recibos `summary.json` antes da revisão.

```text
cb28104d0ccfd0a8764bfc3b90295e7aa8977588599e4f275cf345ee2707f809  base-r1/summary.json
a75f84b95906ee710c313ed9d5776b8d0a44cd0e58fdb6e544d6621f3f503278  combined-lv2-r3/summary.json
d1c74a1c78efd506652ad18a00d594c7623938c3324906d35da64e8d9026c35f  flip-r4/summary.json
```
