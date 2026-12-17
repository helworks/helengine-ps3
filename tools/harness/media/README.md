# PS3 · capacidade de streaming

O [perfil de I/O](../helworks_io.h) confere uma árvore de conteúdo uma vez no início do processo, antes de entrar no RPCS3. O limite é independente dos quatro [ajustes de tempo](../README.md). Omitir as duas variáveis preserva o comportamento anterior e o formato original do JSON.

~~~bash
export HELWORKS_BD_ROOT="$DISC_ROOT"
export HELWORKS_BD_CAPACITY=2
~~~

Use o caminho absoluto da árvore de disco que será montada, visível pelo processo dentro do contêiner. Mantenha-a imutável durante a execução. A validação exige pelo menos um byte, percorre subpastas e rejeita entradas simbólicas, arquivos especiais e erros de enumeração. Um parâmetro ausente do par, fator inválido, raiz inválida ou excesso de capacidade resulta em `HELWORKS_IO_ERROR` e saída 64.

O fator decimal de 1 a 16 multiplica um orçamento experimental de 50.000.000.000 bytes antes de arredondar para baixo a setores inteiros de 2.048 bytes. O teto varia de 49.999.998.976 a 800.000.000.000 bytes. Cada arquivo consome seu tamanho lógico arredondado para cima ao setor. O cálculo em 64 bits compara cada tamanho com o saldo disponível antes da soma. Buracos em arquivos esparsos contam, assim como cada nome de um hard link. Metadados de sistema de arquivos, diretórios e layout de autoria ficam fora do orçamento.

Confira `media` no JSON de `HELWORKS_IO` e `helworks_io.media` no status do produtor. Os campos são `bd_capacity`, `limit_bytes`, `logical_bytes`, `allocated_bytes` (ocupação calculada em setores) e `files`. A raiz declarada é responsabilidade do lançador. O recibo não verifica a identidade da montagem LV2, nem alterações posteriores. O limite não muda o espaço reportado ao jogo, o tamanho físico da mídia, a imagem, os HDDs ou a quantidade cumulativa de leituras. Uma árvore de USRDIR cobre apenas esse subconjunto do disco.

## Verificação no host

Execute em `tools/harness` com `WORK` igual à reserva privada do Sweet Storage e `PS3_TREE` apontando para um pacote existente. No Windows, compile o executável com extensão `.exe`.

~~~bash
export TMPDIR="$WORK" TEMP="$WORK" TMP="$WORK"
export HELWORKS_TEST_CONTENT="$PS3_TREE"
g++ -std=gnu++23 -fno-exceptions -O2 -Wall -Wextra -Werror media/stream.cpp -o "$WORK/stream"
python3 -B -m unittest -v media.test_media
~~~

Os testes de fronteira requerem um volume com arquivos esparsos. Sem `HELWORKS_TEST_CONTENT`, o teste de pacote é omitido. A sonda lê o maior arquivo em blocos de 256 KiB, copia para um arquivo privado, relê e compara os bytes. Também verifica o último byte de um arquivo esparso acima de 4 GiB e rejeita excesso causado só pelo arredondamento por arquivo.

Na execução local com `builds/helengine-ps3/package/core/USRDIR`, os 117 arquivos somaram 33.282.169 bytes lógicos e 33.472.512 bytes em setores. A sonda confirmou 16.777.361 bytes em cada canal de transferência. Em arquivo esparso, 49.999.998.976 bytes passaram a 1×, um byte adicional foi recusado a 1× e lido a 2×. O teste da sonda chama o perfil diretamente e não mede desempenho emulado. O patch aplicou sobre as três unidades fixadas pelo preparador com produtor de hash iniciado em `1dca71fb`. Compilação completa, boot e retorno do status em execução exigem validação separada.
