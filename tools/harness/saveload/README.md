# PS3 · SaveLoad no RPCS3

**O controlador R7 salva e restaura por reexecução.** Confira o
[teste de restauração](REPLAY.md) no boot, no menu e no Cube Test.
A serialização nativa de uma máquina RPCS3 completa continua bloqueada.
Há um experimento separado de
[restauração de oito bytes na mesma pausa](#checkpoint-de-edição-do-demo-disc).
A auditoria original cobriu o RPCS3 v0.0.42
`2d103407f8715a4feff64012bd2d195878965822` com os hooks do diretório work,
o produtor incremental de pause-recover-20261215-r4 e o contrato do servidor
EmuCap `36f5284b0d3001297bb8c6800f0dd346c42e249f`. O checkout local de
referência e o catálogo histórico de platform-resume são anteriores.
Os hashes individuais em audit.py identificam os bytes consultados.
O ensaio foi estático, sem abrir o emulador.

## Checkpoint de edição do Demo Disc

O adaptador experimental acrescenta uma região de depuração privada
`elapsed_checkpoint` e torna `vm` e `main` somente leitura. O alvo é a
palavra de oito bytes lida pela instrução LFD em 0xd2228 no Update do
Demo Disc. O observador da R4 identifica a instância de Core e o valor
lido no guest. A rotina verifica de novo o ponteiro de Core em 0x10032688
e só aceita o campo em Core + 0x210.

Uma leitura em offset zero retorna 120 bytes. Os primeiros 64 são o SHA-256
hexadecimal do launch ID. Seguem sete inteiros de 64 bits em big-endian,
na ordem época de pausa, quadro, ticks de 80 MHz, número do evento de PPU,
endereço do campo, valor observado e valor atual. A primeira escrita aceita
apenas a inversão do último bit do registro. A seguinte precisa devolver
o registro inicial inteiro. Um compare-exchange na vista base verifica
o valor esperado na memória nas duas transições. O código recusa outra
edição e bloqueia o avanço enquanto a restauração estiver pendente.

Cada transferência roda na thread principal com o serviço aguardando a
resposta. A operação exige a pausa cooperativa confirmada, o mesmo RSX
parado, acesso de leitura e escrita nas duas vistas compartilhadas da
mesma página, sem execução ou notificação de falta na página guest.
O registro contém o endereço guest e não retém ponteiros do host. Se a conexão
cair com a edição pendente, descartar a sessão privada sem retomar.

O PS1 preserva o contador de sessão ao restaurar uma máquina anterior em
`ps1-code/rerun/checkpoint.py`. Esta prova PS3 cobre uma edição reversível
no mesmo halt. Não restaura outra época, RAM completa, CPU, SPUs, RSX,
kernel, arquivos ou efeitos de entrada. `supports_state()` permanece falso
e o experimento não produz um arquivo EMUCAPP1.

### Resultado no RPCS3

O [recibo da execução](elapsed-run.json) registra dois ciclos completos no
quadro 260. A cada ida e volta, o cliente leu os oito bytes diretamente
pela região `vm` e comparou a PPU exposta por `get_state`, o relógio e a
época de pausa. O ensaio confirmou onze recusas. Oito adulteravam campos
do registro, duas repetiam uma edição pendente e uma reutilizava a edição
do quadro 260 no 261. O guest avançou até o 262 e o controle respondeu ao
encerramento solicitado depois da prova. O hash do registro varia com o
launch ID. O recibo é um resumo, sem o diário privado para replay.

### Reproduzir a compilação privada

No diretório desta página, use uma reserva individual Sweet Storage já
verificada em `$LEASE`. A receita deriva da R7 e exige uma pasta nova no
servidor privado configurado em `build_elapsed.py`. Se o produto já existe,
use diretamente o comando de execução com os hashes verificados.

```powershell
$env:TEMP = $env:TMP = $LEASE
g++ -std=c++20 -O2 -Wall -Wextra -Werror test_elapsed.cpp -o "$LEASE\elapsed.exe"
& "$LEASE\elapsed.exe"
python -B -m unittest discover -v
python -B build_elapsed.py
python -B run_elapsed.py 92051a04ddee8ccb8f7ac508683bf98eef1f96aa9ddaf84058c9c568ed5326b9 2569448d56087a2a35a1e04b6d7450b1c22314ebb691b80a0dc95ff3d1a434a0
```

O primeiro argumento é o SHA-256 do RPCS3 experimental e o segundo é o
do recibo `build.json`. O build usa o slot 6 e a CPU 7. O ensaio usa o
slot 7 e as CPUs 0, 1, 4 e 5. O processo só vê a tela Xvfb interna.
O diário e os bytes lidos ficam no tmpfs do contêiner, descartado ao sair.

## Reproduzir a auditoria estática da R4

Em uma reserva MCP Sweet Storage privada, reunir cópias sem conversão de
final de linha destes sete arquivos na raiz da reserva.

- RPCS3 em work/rpcs3, `rpcs3/Emu/System.cpp`.
- Incremental R4 em incremental/emucap, `emucap_rpcs3.cpp`, `emucap_producer.cpp` e `emucap_producer.h`.
- Servidor, `src/live/state_binding.rs`, `contracts/catalog.json` e `contracts/exceptions.json`.

Na raiz de helengine-ps3, usando Python 3.11 e a variável LEASE com o caminho
absoluto da reserva, executar no PowerShell

```powershell
python -B tools/harness/saveload/audit.py $LEASE
python -B -m unittest discover -s tools/harness/saveload
```

O auditor retorna 2 após confirmar a indisponibilidade, com as linhas dos
fontes e as obrigações T4. Arquivo ausente ou alterado causa erro de leitura
ou de hash. Os quatro testes usam dados sintéticos em memória.
`envelope.verify` recebe um stream binário, bytes do arquivo irmão
`.emucap-binding.json`, identificador da geração que salvou, identidade de
conteúdo, quadro e SHA-256 observados independentemente. Ele verifica o
cabeçalho EMUCAPP1, os limites de leitura e a composição do digest Rust.
Um payload opaco pode passar essa verificação. O resultado mantém
`qualification=False` e o digest do registro não autentica o remetente.

## Por que ligar os métodos diretamente falha

1. O backend R4 devolve falso em supports_state e nos dois métodos
   (emucap_rpcs3.cpp, linhas 184–186). O produtor omite ambos na linha 933.
   A exceção rpcs3.timeline.blocked é de outra funcionalidade.
2. O produtor chama save_state na thread de serviço e precisa receber o
   payload para gravá-lo atomicamente. O caminho nativo de gravação passa por
   Emulator::Kill (System.cpp, linha 3419). A preparação pode recusar SPUs,
   contexto VDEC ou operações de savedata. O encerramento chama
   emucap_rpcs3_stop na linha 3612. Esse hook cancela a pausa, chama
   g_producer->stop e espera pelo join da thread de serviço
   (emucap_producer.cpp, linha 858). Se a própria thread aguardar essa
   gravação, há dependência circular. A serialização ocorre depois do
   desmonte parcial e a escrita ainda pode falhar.
3. O carregamento parte de make_savestate_reader no boot e valida versões
   (System.cpp, linhas 1227–1294). O produtor Linux já permite exec com
   preservação de PID e conexão Control por restarts_to_load. Essa opção
   cobre apenas carga. A conclusão exige startup_ready, restore_validated,
   frozen e halted (linha 1190). O R4 não implementa esse protocolo.
   prepare_self_paced substitui o quadro recebido pelo frame_count real,
   que deriva de g_flips. Forçar o contador esconderia uma restauração
   incompleta. O experimental/README.md do servidor também mantém aberta
   a cobertura de kernel, dispositivos e replay.

## Integração nativa a validar numa futura revisão privada

- Primeiro separar a vida do transporte da vida do guest e definir um ponto
  de captura reversível com PPU, SPU, RSX, temporizadores, HLE, VFS, mídia,
  input e observadores R4 no mesmo instante. A barreira R4 já retém um
  renderer e o libera após o join. Não reutilizar esse ponteiro após teardown.
  Antes de oferecer save, demonstrar continuação inalterada e recusa sem
  mutação nos erros. Um replay de inputs só serviria após provar determinismo
  de todos os atores e controle dos efeitos externos.
- O catálogo atual exige STATE.SAVE.FRAME.1 e STATE.SAVE.BINDING.1.
  Rejeitar parada dentro do quadro e caminho relativo antes de mutação.
  Para carga, validar o vínculo com o conteúdo ativo antes do backend.
  Testar recusa de registro ausente, versão errada, mídia diferente e bytes
  truncados, com guest ainda congelado e sessão operacional.
- Antes de confirmar a carga, recuperar o estado real, verificar o quadro,
  o vínculo com mídia e a coerência entre CPU e dispositivos. Exigir ida e
  volta pelo controle, progresso até resposta terminal e execução posterior.
  Repetir cargas consecutivas e comparar memória, registradores, imagem,
  relógios e reação ao input com a continuação original. A exceção de
  Timeline continua intacta até uma prova específica.
