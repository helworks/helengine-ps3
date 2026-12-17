# PS3 Pause

A auditoria roda offline no workspace, com Python 3.11, FFmpeg, ffprobe e Node. O coletor Linux mantém o diário e o master privados. O verificador usa a mesma cópia preservada do Demo Disc validada pelo observador R4, incluindo ELF, mapa e assets. Uma execução de censo, um ensaio sem vídeo ou um conjunto de tentativas combinadas não satisfaz o contrato.

## Preparação

Use uma reserva própria de Sweet Storage para `HELWORKS_SWEET_TEMP`. Rode a partir de `helengine-ps3`. O teste usa um transporte simulado, o ELF real e um vídeo de teste sintético. Ele não abre um display, inicia RPCS3 ou acessa a rede.

```powershell
python -B tools/harness/pause/test_pause.py
```

O verificador aceita a pasta fechada pelo coletor com `hashes.json` e todos os arquivos declarados. Confira a política fora da captura. O SHA-256 fornecido ao processo deve ser o da política aprovada antes do ensaio. A pasta pública deve ser nova, fora da árvore do site e da pasta de entrada. A primeira passagem cria `RUN/bundle`. A segunda repete a leitura sem modificar a evidência.

```powershell
python -B tools/harness/pause/publish.py build $RUN $PUBLIC --policy-sha256 $PIN
python -B tools/harness/pause/publish.py review $RUN $PUBLIC --policy-sha256 $PIN
```

Apenas a pasta pública com dois clipes, recibo, manifesto e linha do tempo pode seguir à revisão para publicação após as duas passagens. A pasta privada contém leituras de memória e caminhos locais.

## O que a auditoria verifica

O censo sem corrida livre usa F1, F125 e F260. A coleta de Pause usa F1, F125 e F420. O último alvo deixa espaço para os intervalos de execução livre no menu e os 68 quadros dos dois toques de Cross. O coletor recusa qualquer ultrapassagem. O auditor exige o alvo fixado antes do ensaio e confere cada avanço a partir do quadro anterior.

- Uma geração com lançamento congelado antes da primeira instrução e parada confirmada. O PID e o identificador da geração são comparados com a declaração de processo, o diário e o dono da janela no Xvfb privado. A verificação da janela é pontual e pressupõe isolamento por toda a execução.
- O leitor da corrida livre e os validadores de relógio e de execução de `docs/codex/platform-resume/ps3-pause` reconstroem as respostas e os arquivos binários. São oito amostras por fase, no início, no menu e no Cube Test. As cinco observações da primeira pausa têm intervalos mínimos de um segundo. Uma nova pausa confirma o mesmo estado.
- A identidade do jogo vem dos bytes de .text, da instrução executada no último flip concluído e do relógio de Core na RAM. O PC salvo em uma espera não substitui o testemunho de execução. A comparação de progresso inclui alteração de RAM fora do relógio, avanço da PPU e do jogo, continuidade após uma retomada redundante e recusa de step durante execução.
- O censo confronta os dois extremos da leitura com o mapa de blocos. A revisão de cada amostra confere também os bytes das páginas de vídeo em `vm-video`, o hash emitido pelo RPCS3 e as guardas da pilha. As páginas de vídeo devem permanecer idênticas enquanto o jogo está pausado. Uma região não explicada impede aprovação. O escopo é o contrato anunciado da VM e de ppu0. Registradores internos não expostos não são medidos.
- A regra de captura exige um pacote por grab, nenhum quadro duplicado ou descartado, PTS correspondentes, limite de meia janela de 8.333 µs e uma única tolerância de lançamento de até dez segundos. O período julgado começa na requisição do primeiro status em F0. A janela deve pertencer ao processo aprovado antes da primeira amostra em F1.
- Cada fase exige pelo menos 240 imagens idênticas em pausa. A partir da retomada até o comando redundante são necessárias 90 imagens ou mais, com dez imagens distintas, dez mudanças e nenhuma repetição da imagem congelada. Os limites são 200 ms após a resposta e 100 ms antes da próxima requisição. Cada imagem vem do master lossless e mantém a posição original.
- Os 48 critérios são projetados com os validadores da wiki. O vídeo público mostra a última retomada avaliada em um único trecho sem áudio, com os mesmos instantes de apresentação, em HEVC e H.264. A revisão compara a transcodificação com os bytes preservados.
