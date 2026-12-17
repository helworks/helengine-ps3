# Gravação contínua de uma partida PS3

O launcher inicia Xvfb com `-displayfd 5 -screen 0 1280x720x24 -nolisten tcp` dentro de um contêiner privado sem rede, desktop, gerenciador de janelas ou montagens X externas. Exporta `DISPLAY=:N` e `HELWORKS_PS3_XVFB_PID=$!`. Execute o gravador com o mesmo usuário e namespace de PID. São necessários Python 3.10+, libX11 de 64 bits, FFmpeg com x11grab, libx264rgb, showinfo e framehash, e ffprobe.

```python
with continuous.Recorder(out) as rec:
    # Bootstrap e lançamento congelado no mesmo contêiner.
    rec.bind(pid)
    start_ns = rec.mark()
    # Coleta da observação em memória.
    end_ns = rec.mark()
    # Demais observações e parada confirmada do jogo.
```

O coletor chama `bind` uma única vez. O gravador verifica o dono dos sockets do Xvfb e exige que o servidor comece sem janelas visíveis. A gravação cobre o Xvfb inteiro, incluindo o fundo inicial e a saída do RPCS3. Ao vincular o PID, exige exatamente uma janela mapeada de 1280×720, em (0, 0), sem borda, do próprio emulador. O launcher deve excluir outros clientes e desativar OSD e diálogos durante toda a execução. A verificação pontual do PID não detecta uma sobreposição posterior. Não usar em um desktop.

O arquivo privado `master.mkv` preserva os PTS originais de cada amostra em H.264 RGB sem perdas. A amostragem de 60 Hz observa a apresentação do jogo e pode repetir imagens. Ela não conta flips do RSX. Não há áudio, cursor ou interpolação. O vídeo, `capture.log` e `capture-progress.txt` ficam vinculados em `capture.json`. O selo da execução deve cobrir os quatro arquivos.

`continuous.inspect_master(out)` lê os arquivos offline, rejeita alterações, compara contadores, PTS e quantidade de imagens decodificadas e retorna `rgb` (SHA-256 RGB24), `master`, `owner`, `pid`, `bound`, `progress`, `wall`, `origin`, `grabs`, `packets` e `cadence`. Os tempos são inteiros em nanossegundos. `wall` é a época Unix do primeiro grab. `origin` projeta esse ponto no relógio monotônico do diário com amostras antes e depois da captura. O revisor recusa deriva de 2 ms ou mais entre os extremos. Variações transitórias podem escapar dessa comparação. `bound` e `mark()` usam o relógio monotônico. As duas listas de tempos são relativas a `origin`. Para a regra B, o auditor converte as listas em segundos, usa origem zero e subtrai `origin` dos horários do diário antes de convertê-los. A auditoria da cadência e do vínculo das pausas ainda é obrigatória.

## Teste sintético

Indique em `HELWORKS_SWEET_TEMP` uma reserva própria verificada. Execute `python -B tools/harness/capture/test_continuous.py -v`. O teste substitui a entrada X por uma fonte sintética e verifica 66 imagens, sem abrir janelas ou executar RPCS3.
