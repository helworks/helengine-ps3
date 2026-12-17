# PS3 em Docker local

Use somente no PC privado. O Docker Desktop precisa estar no modo de
contêineres Linux x86-64 e ter memória suficiente para a sessão de 8 GiB.
A compilação do jogador e dos shaders continua no SDK do projeto.
O runtime utiliza a imagem de execução da prova R4.

## Preparação

Na raiz de `helengine-ps3`, reserve uma pasta individual no Sweet Storage,
verifique a concessão e configure HELWORKS_SWEET_TEMP, TEMP, TMP e TMPDIR
com esse caminho. O usuário local precisa ter acesso SSH ao servidor privado.
Os comandos usam Python 3.11.

```powershell
py -3.11 -B tools/harness/local/ps3_stage.py --image --private
py -3.11 -B tools/harness/local/launch.py --check
```

O preparador consulta a imagem pelo SHA completo e, se faltar, importa
a saída de `docker image save` por SSH sem registry ou tags. A imagem OCI
`43031fd895a2` ocupa aproximadamente 1,3 GB descompactada. Ela fica sem
tag e pode ser removida por limpezas de imagens não utilizadas. A cópia
do servidor contém somente os arquivos necessários de execução e os
três marcadores exigidos por find_repo_root. Esses marcadores são scripts
de outras plataformas. O launcher de PS3 não os executa.

Os arquivos duráveis privados do preparo no PC fora do Docker são
`builds/helengine-ps3/ps3/harness/runtime/private.tar` (280.494.080 bytes)
e `markers.tar` (71.680 bytes). O primeiro contém o firmware instalado,
RPCS3 R4, emucap-mcp, o adaptador e metadados. Não publique, distribua ou
adicione esses arquivos ao Git. O jogo vem da pasta de iteração local.
As impressões SHA-256 ficam em `ps3_stage.py` e `private.sh`.
Após a validação, descarte apenas a reserva individual do preparo.

O comando `--check` verifica os arquivos dentro do contêiner, resolve as
bibliotecas do RPCS3 com o carregador dinâmico e executa initialize e
bootstrap do MCP. Ele não inicia Xvfb, RPCS3 ou um jogo.

## Iteração

O exemplo usa `tools/harness/local` no caminho de importação e a pasta
`native` como raiz dos pacotes. O SDK produz cada SELF com sua própria
árvore irmã `USRDIR/content`. Termine de publicar os arquivos antes de
pedir o boot. Não modifique o pacote até concluir stop.

```python
from pathlib import Path
from hashlib import sha256
from launch import session

native = Path('../builds/helengine-ps3/ps3/harness/iteration/native')
with session(native) as client:
    for slot in ('00', '01'):
        boot = client.call('launch', {'content_path': f'/game/{slot}/helengine_ps3.fake.self'})
        result = client.call('step', {'count': 1}, timeout=900)
        print(boot['launch_id'], result['frame'], sha256(client.frame(expected=1)).hexdigest())
        client.stop()
```

O cliente inicializa o MCP uma vez, retorna o objeto estruturado de cada
chamada e levanta exceção em erro. O método `frame()` devolve bytes PNG
do framebuffer interno do jogo, sem arquivo ou captura do desktop. O SHA
é do PNG completo. O teste de boot explícito usa o mesmo fluxo.

```powershell
py -3.11 -B tools/harness/local/launch.py --smoke ../builds/helengine-ps3/ps3/harness/iteration/native --versions 00 01
```

A sessão inicia um Xvfb interno sem TCP, com renderização por software,
áudio Null, sem placa gráfica ou dispositivo de som exposto, rede externa
desligada e sistema raiz somente leitura. Os arquivos do jogo ficam
montados em `/game` somente para leitura. A imagem não recebe montagem
do desktop, socket do Docker ou diretório de usuário. A geração abre
congelada. A parada encerra o processo RPCS3. O cache LLVM, o perfil
de execução e os arquivos descompactados vivem na memória temporária do
contêiner e desaparecem quando a sessão termina. Não há transmissão ao vivo.

## Validação local

O teste `--versions 00 00` iniciou duas gerações distintas no mesmo
contêiner com o SELF `90ed82b5689f5d1d568a141049431f97e765c5df8b1fbe3a2d15c5742c55f756`.
Ambas pararam em F1 e devolveram o PNG
`00e0f68af7692f73a2e439104308c7f1fca738730efd715b4c975a2856e93781`.
O cliente validou a origem congelada, as dimensões, a contagem de bytes,
o SHA e a conclusão do stop. A primeira compilação LLVM levou cerca de
cinco minutos neste PC. O segundo boot levou menos de um minuto com o
cache ativo. Esses tempos aproximados não medem o desempenho da cena.
Este teste cobriu o A duas vezes. O teste seguinte cobre a troca A/B.

## Rota Code de desenvolvimento

Para iteração rápida use `session(native, development=True, decoder='interpreter')`.
O perfil seleciona Interpreter (static) para PPU e não persiste o cache.
O perfil padrão `session(native)` preserva LLVM com cache descartável.
Não use os perfis de desenvolvimento em provas.

O modo `session(native, development=True)` usa LLVM com cache entre
contêineres. Ele mantém gerações em `runtime/dev-llvm`, com exclusão
mútua no Windows e manifesto SHA-256 dos arquivos ao encerrar sem erros.
Ambos os modos de desenvolvimento exigem a pasta original
`iteration/native`, os SELF 00 e 01 conferidos em dev_cache.py e o
conteúdo correspondente. O manifesto também vincula imagem e runtime.
Mantenha o diretório privado. Cada execução usa uma cópia em uma reserva
Sweet Storage exclusiva. O manifesto só muda depois da parada bem-sucedida.
Uma entrada listada ausente ou alterada interrompe o lançamento. Arquivos
extras de uma execução interrompida ficam fora da montagem.

```powershell
py -3.11 -B tools/harness/local/route.py interpreter 00 01 00
py -3.11 -B tools/harness/local/route.py llvm 00
```

O diagnóstico observa F1 e F125, envia Cross duas vezes (4 quadros
pressionado e 30 solto por vez) e valida o Code em F260 e F280 usando
`witness.ppu.Binding`. Os tempos em segundos abaixo vão do pedido de boot
até o PNG de cada quadro, sem o preparo do contêiner. São amostras locais
em duas CPUs, sujeitas à carga do PC.

| Perfil do A | F1 | F125 | F260 | F280 |
| --- | ---: | ---: | ---: | ---: |
| LLVM, cache vazio | 290,656 | — | — | — |
| LLVM, outro contêiner com cache | 17,313 | 22,344 | 25,594 | 26,157 |
| Interpretador, outro contêiner | 13,140 | 18,187 | 21,297 | 21,719 |

Na sequência independente A/B/A, o interpretador alcançou F280 em
16,844 / 17,141 / 22,157 segundos. Os hashes PNG do A coincidiram nos
quatro pontos com os do LLVM. Em F260 e F280 as leituras do HUD mostraram
Tick 99 e 119, resultados 298 e 358 para A e 496 e 596 para B.
