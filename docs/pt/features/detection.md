# Detecção automática

Cada arquivo é classificado pelo que **contém** (`core/sniff.py`), nunca pelo nome: `bands.in` pode ser input do
`pw.x` ou do `bands.x`. Em seguida cada módulo de cálculo declara os **papéis** (`FileRole`) de que precisa e
`core/detection.py` roda todos os módulos do `REGISTRY` sobre a pasta.

| Selo | Módulo | Precisa de |
|---|---|---|
| `BANDS` | bandas | pw.x `bands`, saída do bands.x, energia de Fermi (SCF) |
| `PDOS` | PDOS | arquivos `pdos_atm#*` (na pasta ou em `orbitals/`), SCF/NSCF |
| `RELAX` | relax / vc-relax | saída do pw.x com `calculation` relax/vc-relax |
| `CONV` | teste de convergência | SCFs em `outputs/` em que só os cortes ou só a malha mudam (a malha vem de `inputs/`) |
| `SCF` | convergência do SCF | saída do pw.x |
| `TPW` | thermo_pw (sem gráfico) | `thermo_control` (`&INPUT_THERMO`) ou uma saída do thermo_pw |
| `W90` | Wannier90 e BoltzWann (sem gráfico) | um `.win` ou arquivos de dados do BoltzWann |
| `CALC` | genérico | qualquer saída/entrada QE (habilita Resumo e 3D) |

- SCF ausente: procurado em pastas irmãs `*scf*`. Qualquer papel faltando pode ser mapeado à mão
  (diálogo de mapeamento, lembrado por pasta em `.lain/`).
- Uma pasta do thermo_pw nunca é um `RELAX`: o input `relax` dela é o que o thermo_pw lê.
- Estado dos arquivos: além das saídas do QE, o `.wout` (`wannier90.x`) e o `.wpout` (`postw90.x`) mostram `OK` /
  `INCOMPLETO`, pela linha `All done` em que terminam (`.nnkp written.` no `wannier90.x -pp`). O input do
  `pw2wannier90.x` se distingue do input do `pp.x` pelas chaves `seedname`, `wan_mode` ou `write_*`.
- Spin-polarizado: bandas de dois `bands.x` (`spin_component` 1 e 2) e PDOS com dois canais são reconhecidos.
- Cache por `(caminho, mtime, tamanho)`; o `sniff` lê só cabeça e cauda de arquivos grandes.

Veja o diagrama em [Arquitetura ▸ Detecção](../architecture/detection.md).
