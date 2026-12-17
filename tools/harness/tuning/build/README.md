# RPCS3 experimental de tuning

O destino privado é `/mnt/media_8tb_1/helworks-runs/ps3-harness/tuning-build`. O build ps3tune-6b1f8192f3f2@rpcs3-2d103407f871 tem SHA-256 `7bdf67188a644d9ff75096b5a7f375836e5c90b18ca18ec960a10060bf36464f`. É uma variante da R5 com controles de CPU, RSX, memória e I/O. Não inclui a extensão de vídeo da R6. Para verificar o produto sem iniciar o emulador, execute os comandos abaixo dentro do destino.

```bash
echo '0a3d31391b94cb1580c09fd52bc8c2fb4f424267e74cab88698d0e5cbff36806  products.sha256' | sha256sum -c -
sha256sum -c products.sha256
sha256sum -c recipe.sha256
python3 -B verify.py . 8117239052d7fa03022c457ce724303c5a765755d9d7cb06643d79404c37e7f1
```

A receita `python -B tools/harness/tuning/build/deploy.py` usa o destino SSH indicado por HELWORKS_SSH_TARGET e exige uma pasta de saída inédita no servidor. Para uma tentativa interrompida antes de criar o binário ou o recibo, HELWORKS_RETRY_RECIPE aceita o hash do manifesto da tentativa anterior. A retomada exige a conferência dos arquivos, sem links simbólicos. A receita bem-sucedida teve digest `c519f09eb8ab02951ae9d8daca2f3ad11318e80e98d718bfd9fd6545c87816b5`.

O contêiner sem rede monta a árvore do RPCS3 e o cache da R4 em leitura. Cópias em memória recebem os dois fontes PPU da R4, a instrumentação de memória da R5, o patch do diretório tuning e o patch rpcs3-io.patch com helworks_io.h. O plano do Ninja restringe a compilação a nove unidades, à geração de dependências e aos dois links. O slot 6 usa as CPUs 6 e 7 com prioridade baixa. O build validado consumiu 277,54 s de CPU e atingiu 1.357.479.936 bytes no cgroup.

O verificador confere a identidade do diff, os marcadores de memória e os controles de tuning no ELF. A lista de canais de mídia guarda o sufixo HDD_WRITE, ao qual o processo adiciona o prefixo HELWORKS_ em tempo de execução. A presença do marcador não mede vazão. A validação em jogo exige ensaios separados.
