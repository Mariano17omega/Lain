# Bandas

SCF, `pw.x` com `calculation='bands'` ao longo de um caminho de alta simetria, e `bands.x`.

- **Arquivos**: o SCF, `bands.in` (pw.x), `bands_pp.in` do `bands.x` (ou `bands_pp_up.in` / `bands_pp_dw.in` para um
  SCF com spin colinear — um por canal) e `bands.qsub`.
- **Campos**: **Caminho de alta simetria** (texto, abaixo), **Arquivo das bandas** (`filband`, padrão `./band`;
  `./band_up`/`./band_dw` por canal). No modo Padrão só o caminho é pedido: `nbnd` vem do SCF.
- **Caminho**: uma linha por ponto, como no `K_POINTS crystal_b` (coordenadas na base recíproca):

    ```
    0.50000000 0.00000000 0.00000000   20  ! X
    0.00000000 0.00000000 0.00000000   20  ! GAMMA
    ```

    - `k1 k2 k3`, os pontos até o próximo e, depois de `!` (ou `#`), o rótulo. Linhas vazias ou só de comentário são
      ignoradas; a vírgula é lida como ponto decimal.
    - `1` (ou `0`) pontos salta para o ponto seguinte (`X|U`). O número da última linha não conta: o arquivo gerado sai
      com `1` nela.
    - Um `K_POINTS crystal_b` colado de um input, com o cabeçalho e a contagem, é aceito. Uma linha que não pode ser
      lida fica marcada e bloqueia **Criar**.
    - *Distribuir pelo comprimento* reescreve só o número de pontos de cada segmento; o Lain marca o segmento que
      colapsa no eixo x do `bands.x`.
- **Avisos**: segmentos que colapsam no eixo x; dois pontos do caminho iguais em sequência (o `bands.x` deixa o
  `.gnu` vazio); `tot_magnetization` no SCF (o `bands.x` do QE aborta com magnetização restrita: os `pw.x` rodam e as
  bandas só saem da saída do `pw.x`). Um `disk_io` `nowf`, `minimal` ou `none` é tirado dos inputs gerados, com aviso,
  porque o `bands.x` precisa dos `wfc*.dat`.
- **Script**: pw.x SCF → pw.x bands → `bands.x` (um por canal).
- O resultado é detectado como `BANDS` — veja [bandas](../plots/bands.md).

Código: `core/calc_create/types/bandas.py`, `core/calc_create/kpath.py`; template `qe/bandas/bands_pp.in.j2`,
`qsub/bands.qsub.j2`.
