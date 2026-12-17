# Amostragem nativa da apresentação do PS3

O módulo substitui a entrada e o leitor de horários do gravador em `capture/continuous.py`. Mantenha todos os controles de isolamento descritos em `capture/README.md`, incluindo Xvfb privado de 1280×720×24 vazio antes da inicialização, sem desktop, OSD, áudio, cursor de software ou outros clientes. Use exclusivamente o launcher isolado. O executável C é interno e depende da admissão do servidor pelo Python.

## Integração

Monte esta pasta em `/sampling` somente para leitura. Dentro do contêiner, compile com `bash /sampling/build.sh /tmp/ps3-sample` antes do ensaio no tmpfs executável. Requer gcc, pkg-config, pthread, X11, Xext, libavformat, libavcodec e libavutil com libx264rgb. Conserve o FFmpeg e o ffprobe compatíveis com a revisão. Inicie Xvfb com afinidade ao CPU 4. O processo deve ter acesso aos CPUs 4 e 5 e usar UID 1000. Reserve ao menos 113 MiB de RAM para a fila e espaço adicional para codec e master.

Com `/sampling` e `/capture` no caminho de importação, use `from native import Recorder`. O contrato é `with Recorder(out,sessions=1) as rec`, ou `sessions=4` para quatro gerações. Cada lançamento exige `rec.bind(pid)`. `rec.mark()` retorna o relógio monotônico em nanossegundos. O lançamento e as pausas continuam sob controle do coletor.

## Semântica dos horários

A thread do CPU 4 pré-aloca e toca todas as páginas dos 32 slots XShm. Ela agenda prazos absolutos a cada 16.667 µs e faz espera ativa nos últimos 400 µs. Os prazos servem apenas para acordá-la. Cada linha `[PS3_XSHM]` registra o índice, o relógio Unix em microssegundos imediatamente após XShmGetImage, o intervalo de leitura no relógio monotônico em nanossegundos e a ocupação da fila. A thread do CPU 5 copia o slot e codifica BGR0 em H.264 RGB QP 0 sem B-frames. O PTS entregue ao codec é a leitura Unix real. Matroska arredonda a milissegundos. Saturação da fila, falha X, erro do codec ou divergência de contagem abortam o ensaio.

Para revisão use `from sampling.native import inspect_master` na pasta harness. `inspect_master(out,sessions=1)` ou `sessions=4` verifica a correspondência integral, valida os intervalos e identifica `cadence.backend` como `xshm` ou `x11grab`. Para XShm informa também `maxReadNs` e `maxPending`. A política deve conferir o backend e aplicar a regra B completa, inclusive B1, com os horários observados. Nenhum limiar muda. `python -B tools/harness/sampling/test_native.py` testa atrasos e rejeição de registros corrompidos sem X.

## Verificação sintética

A imagem 43031fd895a2 com dependências de mídia em leitura compilou o código com avisos tratados como erro. Em Xvfb privado com preenchimentos de cores variáveis, 498 amostras produziram 498 quadros decodificados (493 distintos), desvio máximo de pacote de 500 µs e atraso máximo acima do mínimo de 4.609 µs. O ensaio não inclui carga do RPCS3, LLVM ou varredura de memória. A latência de atendimento do próprio Xvfb e a preempção pelo sistema continuam relevantes.
