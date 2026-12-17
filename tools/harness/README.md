# PS3 · harness do Demo Disc

- [Depurador interativo de Code](local/README.md#depurar-a-cena-code) com inspeção da PPU, histórico de quadros, ramificações de entrada e comparação A/B.
- [Repetição de entradas no Cube Test](restart/README.md) com comparação de memória e vídeo da VM nas quatro partidas R7.
- [Checkpoint e timeline por reexecução](saveload/REPLAY.md) com comandos de entrada, restauração em outro processo e troca de ramos no controlador R7.

- [Preparação do projeto C#](prepare/README.md), [iteração local e controles](iteration/README.md), [runtime isolado](local/README.md) e [verificação do código PowerPC](witness/README.md).
- [Relógio, memória e tracer RSX](tuning/README.md) e [capacidade da mídia](media/README.md).
- [Coleta no servidor](runtime/README.md), [Pause](pause/README.md), [Frames](frames/README.md) e [limitações de SaveLoad](saveload/README.md).

## Limites experimentais de I/O no RPCS3

O [patch](rpcs3-io.patch) acrescenta ao RPCS3 um [perfil de temporização](helworks_io.h) lido no início do processo. No código consultado, as chamadas LV2 chegam ao sistema de arquivos do host sem esses limites. O perfil impõe uma duração mínima por operação. Ele não acelera o dispositivo físico, não altera os ticks do relógio determinístico e não representa uma medição de hardware PS3.

| Operação | Fator | Referência configurável | Valor experimental de 1× |
| --- | --- | --- | ---: |
| Leitura em /dev_bdvd | HELWORKS_BD_READ | HELWORKS_BD_READ_BPS | 9.000.000 bytes/s |
| Mudança de posição em /dev_bdvd | HELWORKS_BD_SEEK | HELWORKS_BD_SEEK_US | 120.000 µs |
| Leitura em /dev_hdd0 e /dev_hdd1 | HELWORKS_HDD_READ | HELWORKS_HDD_READ_BPS | 50.000.000 bytes/s |
| Escrita nesses dois HDDs | HELWORKS_HDD_WRITE | HELWORKS_HDD_WRITE_BPS | 40.000.000 bytes/s |

Cada fator é um inteiro decimal de 1 a 16. Com os quatro fatores presentes, o modo é paced. Sem fatores e sem ajustes de referência, o modo é bypass. HELWORKS_IO_MODE pode selecionar paced explicitamente com os quatro fatores ou bypass para comparar com o host. Um conjunto parcial é inválido. As referências de transferência aceitam de 1.000.000 até 1.000.000.000 bytes/s e a latência de 1 até 1.000.000 µs. Não usar sinais, espaços ou zeros à esquerda. HELWORKS_IO_RUN_ID aceita 32 dígitos hexadecimais minúsculos opcionais. Erro de configuração produz HELWORKS_IO_ERROR e saída 64 antes da execução. Para alterar os valores, reinicie o processo.

O [controle de capacidade para streaming](media/README.md) é opcional. Declare juntos `HELWORKS_BD_ROOT` e `HELWORKS_BD_CAPACITY` para conferir a árvore uma vez antes do boot. A verificação também funciona em bypass.

## Integração privada

O [preparador](prepare_io.py) exige fontes nas versões conferidas e Git disponível. Cria somente uma pasta nova. Use uma área de trabalho privada, verificada e ainda válida. Defina RPCS3_ROOT como o diretório que contém rpcs3/main.cpp. Execute a partir desta pasta.

~~~bash
python3 -B prepare_io.py "$RPCS3_ROOT" "$WORK/io"
~~~

Se a compilação sobrepõe o produtor comum, informe também `--producer "$COMMON/emucap_producer.cpp"`. Escolha o fonte realmente compilado. O arquivo de destino continua dentro da árvore privada do RPCS3. Não modifique o produtor compartilhado. Monte os quatro arquivos a seguir nos caminhos correspondentes da cópia de compilação e reconstrua as três unidades C++ e os links afetados. Em cache com fontes sobrepostas como o da R4, o manifesto anterior que permite somente cinco objetos específicos não serve para esta experiência. Inspecione o plano e use identidade de build própria. Preserve o binário anterior.

- rpcs3/main.cpp
- rpcs3/Emu/Cell/lv2/sys_fs.cpp
- rpcs3/Emu/emucap/emucap_producer.cpp
- rpcs3/Emu/helworks_io.h

Exemplo de ambiente do processo privado, incluindo o repasse das variáveis para dentro do contêiner quando usado.

~~~bash
export HELWORKS_BD_READ=4 HELWORKS_BD_SEEK=2
export HELWORKS_HDD_READ=1 HELWORKS_HDD_WRITE=1
export HELWORKS_IO_RUN_ID="$(python3 -B -c 'import secrets; print(secrets.token_hex(16))')"
~~~

O executável emite uma linha de stderr com prefixo `HELWORKS_IO ` seguido de JSON com platform igual a ps3, io contendo bd_read, bd_seek, hdd_read e hdd_write, mode e run_id quando informado. A resposta status do produtor inclui o mesmo formato em helworks_io. Confira a identidade e os fatores devolvidos. Em bypass, io contém valores neutros 1 e requested preserva o pedido. base_bps_seek_us registra os parâmetros. bytes_seek_count soma bytes concluídos ou mudanças de posição. waited_ns soma o tempo observado de espera adicional no host. Os contadores são atômicos individuais. Compare amostras em repouso. Um valor zero pode indicar ausência de chamadas nesse dispositivo ou host já mais lento que o piso. Iniciar um SELF em diretório do host não garante acesso via Blu-ray.

## Limites e testes

Leitura e escrita cobrem sys_fs_read, sys_fs_write e operações posicionadas fcntl 0x8000000a e 0x8000000b. A seleção usa o volume resolvido. Apenas sys_fs_lseek bem-sucedido com mudança de posição cobra seek de Blu-ray. Sem penalidade implícita por abertura ou leitura aleatória. Operações simultâneas podem se sobrepor. O modelo não serializa uma fila física. Desconta o tempo já gasto desde o início da operação, solta a trava do volume antes de esperar e verifica parada a cada fatia de até 2 ms. A granularidade do agendador pode alongar esperas curtas. O perfil não cobre carregadores que acessam arquivos diretamente no host, mídia DVD, sincronização de disco nem I/O externo ao caminho LV2 instrumentado.

Em pasta temporária privada indicada por WORK, com as variáveis de temporários do compilador apontando para ela, valide o componente do host sem SDK do console.

~~~bash
export TMPDIR="$WORK" TEMP="$WORK" TMP="$WORK"
export HELWORKS_TEST_PROBE="$WORK/io-test"
g++ -std=gnu++23 -fno-exceptions -O2 -Wall -Wextra -Werror test_io.cpp -o "$HELWORKS_TEST_PROBE"
python3 -B -m unittest -v test_io
~~~

Os testes incluem todos os fatores de 1 a 16. O RPCS3 de tuning foi compilado e testado com o Demo Disc. Esse SELF leu de `/app_home`, fora dos canais BD e HDD. A taxa nesses canais ainda depende de ensaio com mídia montada. Compare em lançamentos separados bypass, quatro fatores 1 e um fator alterado por vez, preservando volume, carga, cache e quantidade de bytes. Exija avanço dos contadores no canal pretendido antes de interpretar tempos.
