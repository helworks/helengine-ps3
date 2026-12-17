# PS3 Pause · Censo da memória virtual

`python3 -B apply.py PATH_INCREMENTAL` exige uma cópia privada da R4
e mantém o mapa `ppu_pages4k` e a condição de publicação originais.
O produtor adiciona duas séries de metadados quando a geração está
em pausa, com RSX parado. Cada série cobre 1.048.576 páginas de 4 KiB
em ordem crescente. A codificação é uma lista de pares decimais
`quantidade:valor` separados por vírgulas. O limite é de 32.768
caracteres por campo. Falhas de consulta, truncamentos e alterações
entre os extremos da coleta invalidam a análise.

* `vm_flags4k` contém o segundo elemento de `vm::get_addr_flags`,
  lido atomicamente por página. O bit 128 indica alocação e o bit 1
  indica leitura. O par é necessário para `vm::check_addr`.
* `vm_backing4k` descreve as VMAs Linux do espelho `g_sudo_addr`
  a partir de `/proc/self/maps`. Os bits 1, 2, 4, 8 e 16 indicam
  mapeamento integral da página, leitura, escrita, compartilhamento
  e inode não nulo. O bit 32 exige também uma página compartilhada
  em `g_base_addr` com o mesmo dispositivo, inode e deslocamento no
  objeto. A proteção da vista base pode diferir. Endereços do host,
  nomes, identificadores de arquivos e conteúdo ficam fora da resposta.

No coletor, `census.verify(first, first)` precede qualquer leitura
do plano R4 e `census.verify(first, last)` encerra a verificação da
estabilidade dos campos. Cada página do plano precisa do conjunto
de bits 59 no espelho. O plano exclui vídeo e recusa páginas baixas
e páginas legíveis da reserva SPU. O auditor compara `plannedBytes`
com o fluxo binário, reconstitui as leituras e verifica separadamente
identidade, estado da CPU e duração. Os contadores com sufixo `Alias`
são subconjuntos das categorias correspondentes. Não devem ser somados
para formar o total de páginas.

## Limites

O bit 32 demonstra uma correspondência de mapeamentos. A residência
física, a validade de cada byte, a coerência de caches do renderizador
e a propriedade exclusiva do armazenamento não decorrem dessa relação.
Um bloco pré-alocado pode ter páginas sem alocação lógica. O censo
usa somente metadados e mantém `coverage_complete` falso.

Em `Emu/Memory/vm.cpp` as linhas 843 e 1310 mapeiam as duas vistas.
As linhas 1198–1203 reservam duas páginas de guarda por pilha marcada
com `stack_guarded`. Elas recebem somente o bit 128. Os grupos SPU
usam `alloc_hidden` em `Emu/Cell/lv2/sys_spu.cpp:870`. Cada local
store do grupo tem 256 KiB e começa em 0xe8000000 mais seu índice
vezes 256 KiB, conforme `SPUThread.h:913`. A classificação por faixa
em `describe.py` não infere titularidade de alocações individuais.

Para inspecionar uma amostra privada use `python3 -B describe.py FILE`
sobre o status bruto ou um snapshot com `first`. Para testar o parser
execute `python3 -B test_census.py`. O teste C++20 do host em
`test_census.cpp` cobre intervalos sintéticos e duas vistas de um
`memfd` Linux de 4 KiB em uma reserva virtual sem acesso aos bytes.
O teste não executa RPCS3.

## R6 · bytes do espelho de vídeo

Aplicar `apply6.py PATH_INCREMENTAL` sobre a R5. Reservar uma pasta
privada `vm-video` no destino da captura com modo 0700 e proprietário
igual ao UID efetivo do RPCS3. Definir `HELWORKS_PS3_VM_DIR` com
o caminho absoluto dessa pasta no contexto do processo.

O primeiro status deve confirmar a forma observada em R5. A área de
vídeo começa em 0xc0000000 e contém 59.904 páginas com flags 163.
O restante da janela fica sem alocação lógica. As únicas páginas
alocadas sem permissão de leitura são seis guardas com flags 128,
antes e depois das três pilhas de 256, 4 e 2 páginas no bloco
0xd0000000. Nenhuma delas integra a leitura.

`video.arm` publica um único pedido `fase-índice:época` imediatamente
antes do status final da amostra. O adaptador consome o pedido só no
bloco de status em pausa, confirma de novo o reconhecimento do RSX e
as duas vistas do mesmo objeto. Ele duplica um descritor aberto de
arquivo regular sem links em tmpfs com exatamente 256 MiB. O dispositivo,
inode e offsets devem coincidir com os das duas vistas em toda a
extensão, desde o deslocamento zero. Falhas impedem a emissão de
um recibo válido.

O produtor usa `pread` no descritor para os 234 MiB legíveis em blocos
de 1 MiB. O primeiro passe grava `vm-video/fase-índice.bin` e sincroniza
o arquivo. O segundo repete o SHA-256 sobre a origem. O adaptador repete
as verificações de identidade e pausa entre os passes e ao final.
O último status deve conter `vm_video` no formato
`fase-índice:época:245366784:sha256`. O auditor lê o arquivo inteiro
e exige tamanho e hash idênticos. Falhas deixam artefatos de diagnóstico
e o mesmo nome não pode ser sobrescrito.

Os campos aninhados `pages.videoReadableNotRead` e `coverage_complete`
descrevem o plano R5 de leituras PPU. A etapa adicional registra
`videoBytes`, `videoPages`, `videoSha256` e `stackGuardPages`.
O auditor deve validar ambos os fluxos. O escopo refere-se aos bytes
do objeto compartilhado que apoia o espelho usado pela região `vm`.
Não força sincronização de texturas, não lê páginas de MMIO e não
atesta o estado dos caches internos do renderizador. Dois hashes iguais
não detectam uma alteração transitória seguida de reversão.

Execute `python3 -B -m unittest test_census test_video` nesta pasta.
`test_video.cpp` requer Linux, C++20, o SHA-256 do RPCS3 e o caminho
absoluto de uma pasta de teste privada vazia 0700 dentro da reserva.
Ele testa um memfd sintético com vista base sem acesso, recusa de época,
permissões e duplicata. Em volumes WSL que mostram 0777, a guarda de
diretório deve recusar a pasta.
