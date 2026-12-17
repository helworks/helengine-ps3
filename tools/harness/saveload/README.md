# PS3 · SaveLoad no RPCS3

**Bloqueado no R4.** A auditoria cobriu o RPCS3 v0.0.42
`2d103407f8715a4feff64012bd2d195878965822` com os hooks do diretório work,
o produtor incremental de pause-recover-20261215-r4 e o contrato do servidor
EmuCap `36f5284b0d3001297bb8c6800f0dd346c42e249f`. O checkout local de
referência e o catálogo histórico de platform-resume são anteriores.
Os hashes individuais em audit.py identificam os bytes consultados.
O ensaio foi estático, sem abrir o emulador.

## Reproduzir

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

## Integração a validar numa futura revisão privada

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
