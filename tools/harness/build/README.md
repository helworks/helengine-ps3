# Host privado RPCS3 R5

## Extensão R6 para memória local de vídeo

`deploy_r6.py` confere o digest da receita R5 e monta em memória a sua variante para o slot 6 e as CPUs 6 e 7. Em uma cópia privada do cache R4, aplica memory/apply.py e depois memory/apply6.py, incluindo o cabeçalho vm_video.h. Esta variante não aplica ajustes de tuning. O verificador enviado ao destino exige também vm_video e HELWORKS_PS3_VM_DIR. O executável continua opcionalmente sem coleta de memória de vídeo quando a variável está ausente.

O diretório do servidor é `/mnt/media_8tb_1/helworks-runs/ps3-harness/build-r6`. O produto fixado é ps3vm-8a52b5a4ced1@rpcs3-2d103407f871 com SHA-256 `78adb6b5e061928b5f0cde87864326acd61f90e1dbc0db7c04333ac687d587e4`. A conferência usa a variante de verify.py dentro de build-r6.

```bash
echo '9293782be7cd34691c63acc0f4bd8b81bb8b687d0a78a902e14bf2ffd01cc37e  products.sha256' | sha256sum -c -
sha256sum -c products.sha256
sha256sum -c recipe.sha256
python3 -B verify.py . cb0b957a9dd509ca9d1f57fd041b0302b65e5bbaeece0812aee4d99d06d18241
```

## Origem da R5

A revisão R5 acrescenta os campos vm_flags4k e vm_backing4k à R4, preserva o marcador de fase e usa uma identidade própria derivada do SHA-256 da alteração. A compilação e a revisão do ELF são independentes dos ensaios em execução. Estes scripts não iniciam o emulador.

## Conferir o produto fixado

Dentro de `/mnt/media_8tb_1/helworks-runs/ps3-harness/build` no servidor Linux, use os comandos abaixo em leitura. O verificador exige a identidade do executável, o diff e o recibo. O manifesto também cobre o log e a receita.

```bash
echo 'b575ac6448456409e9f81b6d832816907ac595cc0b50002abe19ecf7865e01c2  products.sha256' | sha256sum -c -
sha256sum -c products.sha256
sha256sum -c recipe.sha256
python3 -B verify.py . f7552443fa05aa01aa61642c076272cc6815062d2193d431c4e830aa807379ac
```

O registro build.json manteve o esquema R4 com build `ps3vm-929ffe87f44d@rpcs3-2d103407f871` e sha256 `ceec53907d7356705ec4958708bdcc6a641c39c515ad82d55a319c287eafd043`. Para verificar fora do servidor, forneça o diretório que contém rpcs3, r5.patch e build.json no lugar do ponto.

## Receita

O comando `python -B tools/harness/build/deploy.py` na raiz de helengine-ps3 exige HELWORKS_SSH_TARGET e um destino novo na mesma estrutura do servidor. O destino atual está preservado. Uma segunda implantação no mesmo caminho falha sem substituir arquivos. A coleta de entradas usa um tar em memória, incluindo memory/apply.py e memory/vm_census.h. O digest esperado de recipe.sha256 é `530f20fc24f4d661c2def59a18d99c0ee5c03bcbe247249b70f6e2a1e0c2a77b`.

O slot 7 protege a compilação. O Docker trabalha sem rede com a imagem existente, duas CPUs, 8 GiB, diretórios temporários em memória e origens em leitura. A cópia privada de 475 MiB do cache Ninja mantém as datas dos arquivos. O plano aceita somente a unidade emucap_rpcs3.cpp e os dois links. A execução de referência consumiu 193,86 s de CPU, com pico de 1.582.178.304 bytes no cgroup. A conferência posterior da R4 confirmou os mesmos hashes do manifesto privado, binário, .ninja_deps e .ninja_log.
