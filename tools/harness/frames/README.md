# Coleta privada de Frames no PS3

O launcher fornece o gravador contínuo, inicia cada processo com perfil limpo e encerra a geração antes de chamar `collect_frames.seal(folder, mode)`. A sessão usa o Demo Disc de Pause, o host [R7](../build/R7.md) e o transporte MCP. A coleta não lança processos. Cada diretório de geração precisa ser novo e ter sua própria pasta `vm-video` com modo 0700, indicada ao RPCS3 em `HELWORKS_PS3_VM_DIR`.

## Sequência

O launcher chama `collect_frames.collect(call, owner, folder, digest, hold, now, rec, mode)` para A1, B1, B2 e A2 nessa ordem, mantendo o mesmo vídeo. F0 identifica o limite anterior à primeira instrução. Depois de confirmar o flip F1, o coletor vincula o PID à superfície de jogo e lê a primeira amostra. A1 e A2 avançam dez vezes um quadro. B1 e B2 avançam dez quadros em um pedido. A comparação independente exige os mesmos estados nas quatro origens F1 e nos quatro resultados F11. O adaptador não oferece restauração de estado para essa comparação.

Somente A2 continua. As fases começam em F11, F125 e F300. Para selecionar Rendering e Cube Test, o coletor envia duas vezes Cross por quatro quadros e aguarda trinta quadros soltos a cada vez. O efeito é verificado pelo caminho executado no jogo. Os dois toques não demonstram a duração elétrica de cada pressão.

Cada fase pede 1, 2, 10 e 60 quadros. São três varreduras depois de +1 e duas depois de cada outro avanço, separadas por ao menos um segundo. No Cube Test, o coletor pede também +600 e verifica recusas de 0, −1 e 1 bilhão. Cada fase termina com retomada, progresso, recusa de avanço enquanto o jogo roda, pausa e duas varreduras. Para o clipe, há doze pedidos de +1 com espera de 550 ms entre eles, seguidos de +30. A espera controla o ritmo de apresentação. O avanço é medido por contadores do convidado.

## Evidência e limites

Cada pasta tem o diário `route.jsonl`, relógios nativos, TTY, identidade, marcas, cobertura e hashes. Cada amostra recebe uma pasta exclusiva `s00`, `s01` etc. O rótulo de transporte R6 sempre termina em `-0`. O coletor transfere o registro JSON, o binário de VM e o arquivo de vídeo da VM para a pasta da amostra antes de reutilizar esse rótulo. A1, B1 e B2 têm duas amostras cada. A2 tem 43. Preservar todas, inclusive as tentativas incompletas, fora do site.

O contador de flips do RSX pode mudar antes de a janela exibir o novo quadro. A memória local de vídeo representa os bytes legíveis da VM. Ela não atesta quais pixels estavam na janela nem inclui caches internos do renderizador. A revisão deve verificar separadamente os patamares estáveis e as transições no vídeo contínuo. Não há pedido de screenshot nem avanço extra para atualizar a imagem.

## Testes locais

Com `HELWORKS_SWEET_TEMP` apontando para uma reserva privada do MCP storage, execute `python -I -B tools/harness/frames/test_collect_frames.py` na raiz de helengine-ps3. Os testes usam o simulador histórico de Pause e arquivos sintéticos. Não validam a apresentação do RPCS3 real.
