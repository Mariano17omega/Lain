# Constantes elásticas (thermo_pw)

As constantes elásticas de um bulk com o `thermo_pw.x`, a partir do seu SCF.

- **Arquivos**: `thermo_pw.qsub`, `thermo_<prefix>.in` (o input do `pw.x` que o thermo_pw lê), `thermo_control`
  (`what = 'scf_elastic_constants'`; o thermo_pw o lê por esse nome, por isso não há campo "Nome do arquivo") e
  `geracao.md`.
- **Conversão do `ibrav`**: um SCF com `ibrav = 0` é reescrito com o `ibrav` da sua rede, na célula primitiva (menos
  átomos, e o thermo_pw roda mais rápido). `nbnd`, `tot_charge` e `tot_magnetization` são divididos pelo número de
  pontos de rede, e a malha de k é refeita com a densidade do SCF; confira as notas e o `geracao.md`. No modo Avançado:
    - **Converter para ibrav ≠ 0** (marcado): desmarcado, o input fica como o SCF;
    - **Tolerância de simetria** (`symprec`, padrão `1e-3` Å, maior que 0 e no máximo `0.1`);
    - **Rede de k-points**: vazia, mostra a que a conversão escolheu; digitada, é a que vai para o input.
- Uma conversão que não é possível (cartão `CONSTRAINTS`, `HUBBARD` com termos `V`, tolerância fora do intervalo…)
  **não bloqueia**: o input fica com `ibrav = 0`, e a nota diz o motivo. Um SCF com `ibrav ≠ 0` é usado como está.
- **Aumentar nstep (relax)** (modo Padrão, desmarcado): o thermo_pw relaxa os íons em cada deformação, com 20 passos.
  Marcado, o campo **Passos máximos** (`nstep`, padrão 100, ou o do SCF se for maior que 20) aparece e o input passa a
  `calculation = 'relax'`, com `&IONS` e `ion_dynamics = 'bfgs'` (o único que o thermo_pw aceita). Com 2 a 19, cada
  relaxação fica com menos passos que o padrão, e há um aviso.
- **Critério de força** (`forc_conv_thr`, modo Avançado): começa como o SCF tem. O manual do thermo_pw recomenda um
  valor menor que o padrão do `pw.x` (`1.0D-3`), por exemplo `1.0D-4`; um aviso lembra disso.
- As outras chaves do SCF não mudam (o thermo_pw liga o `tstress` quando precisa).
- **Script**: cria `./tmp` e roda `thermo_pw.x -nk`; a saída é `thermo_<prefix>.out`. Se alguma relaxação esgotar o
  `nstep`, o [job é marcado como falho](index.md#check-step).

Código: `core/calc_create/types/thermo_pw.py` (a conversão em `core/calc_create/ibrav/`); templates
`qsub/thermo_pw.qsub.j2` e `qe/thermo/thermo_control.j2`.
