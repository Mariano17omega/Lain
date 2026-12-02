# Glossário

| Termo | Significado |
|---|---|
| **QE** | Quantum ESPRESSO (7.1 ou mais novo) |
| **pw.x** | programa de ondas planas do QE: SCF, NSCF, bands, relax, vc-relax |
| **bands.x** | pós-processa as bandas do `pw.x` (`.gnu`/`.dat`) |
| **projwfc.x** | projeta estados em orbitais atômicos → arquivos `pdos_atm#*` |
| **pp.x** | pós-processamento (densidade de carga, XSF) |
| **SCF / NSCF** | ciclo autoconsistente / cálculo não autoconsistente numa malha |
| **relax / vc-relax** | otimização de posições / de posições e célula |
| **BFGS** | algoritmo de otimização usado no relax |
| **PDOS** | densidade de estados projetada |
| **E_F, VBM, CBM, HOMO/LUMO** | energia de Fermi, topo da valência, fundo da condução, orbitais de fronteira |
| **`prefix`, `outdir`, `pseudo_dir`** | chaves do `&CONTROL` do `pw.x` |
| **`.qsub`** | script de job (SGE) |
| **SGE / `qsub` / `qstatus` / `qdel`** | gerenciador de filas, submissão, consulta, remoção |
| **`#$ -N`** | nome do job |
| **`<prefix>.EXIT`** | arquivo que faz o `pw.x` parar com limpeza |
| **NP / NK (pools)** | núcleos do job / `-nk` do `pw.x` |
| **Selo (badge)** | etiqueta do tipo detectado: BANDS, PDOS, RELAX, SCF, TPW, W90, CALC |
| **Projeto** | pasta de primeiro nível de `local_root` |
| **Unidade de simulação** | pasta com inputs e saídas de um cálculo |
| **`.lain/`, `.plot`, `tmp_remote/`, `trash/`** | veja [Organização de pastas](folders.md) |
| **Modo cluster** | navegação nos arquivos remotos — [Modo remoto](remote-mode.md) |
| **Slab / supercélula** | célula com vácuo / célula repetida |
| **Monodentado / bidentado** | adsorvato ligado a um / a dois átomos |
| **MLWF** | função de Wannier maximamente localizada — [visão geral](wannier90/index.md) |
| **Desemaranhamento** | escolha, na janela externa, do subespaço de `num_wann` bandas que preserva a janela congelada — [janelas](wannier90/windows.md) |
| **Janela externa / congelada** | `dis_win_*`: estados que o desemaranhamento pode misturar / `dis_froz_*`: estados mantidos sem alteração |
| **SCDM** | projeções iniciais tiradas da matriz densidade (`auto_projections`) — [projeções](wannier90/projections.md) |
| **Projetabilidade** | fração de um estado que está no espaço dos orbitais atômicos (o `projwfc.x` a imprime) |
| **BoltzWann** | módulo do `postw90.x` que calcula σ, S e κ pela equação de Boltzmann — [transporte](wannier90/fig-transport.md) |
| **TDF** | função de distribuição de transporte, Σ(E), de que saem σ, σS e K |
| **CRTA / τ** | aproximação de tempo de relaxação constante / o tempo de relaxação (`boltz_relax_time`) — [τ](wannier90/fig-transport.md#tau) |
| **PF / ZT / ZT_e** | fator de potência `Sᵀσ S` / figura de mérito `T·PF/(κ_e + κ_L)` / a mesma sem a rede — [κ_e, PF e ZT](wannier90/fig-derived.md) |
| **κ_e / κ_L** | condutividade térmica eletrônica (circuito aberto) / de rede — [κ_L](wannier90/fig-kappa-l.md) |
| **Slack, θ_D, θ_a** | modelo de κ_L de rede; temperatura de Debye; temperatura de Debye acústica, `θ_D·n^(−1/3)` |

## Interface: português ↔ inglês

| Português | English |
|---|---|
| Criar cálculo | Create calculation |
| Sincronizar / Baixar / Enviar ao cluster | Sync / Download / Send to cluster |
| Modo cluster (Ver arquivos do cluster) | Cluster mode |
| Submeter… / Cancelar simulação… / Apagar… | Submit… / Cancel simulation… / Delete… |
| Gerar gráfico / Exportar gráfico | Generate plot / Export plot |
| Bandas com DOS | Bands with DOS |
| Visualização 3D | 3D view |
| Resumo / Comparar com… | Summary / Compare with… |
| Recarregar config.yaml | Reload config.yaml |
| Padrão / Avançado | Standard / Advanced |
