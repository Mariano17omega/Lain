# Projeções iniciais: aleatórias, SCDM e orbitais da PDOS

A minimização do espalhamento Ω não é convexa: o `wannier90.x` parte de um palpite, as projeções
$A_{mn}(\mathbf{k}) = \langle \psi_{m\mathbf{k}} \mid g_n \rangle$ sobre funções iniciais $g_n$, e chega ao mínimo local mais
próximo ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). O Lain oferece três palpites, em três botões de rádio
na aba do `.win`; cada um mostra só os campos dele:

```mermaid
flowchart LR
    A{"Projeções iniciais"} -- "Aleatórias (padrão)" --> B[".win: begin projections / random /<br/>end projections<br/>pw2wan.in sem chaves scdm"]
    A -- "SCDM" --> C[".win: auto_projections = true<br/>pw2wan.in: scdm_proj = .true.,<br/>scdm_entanglement = erfc,<br/>scdm_mu e scdm_sigma"]
    C --> D["pw2wannier90.x monta o .amn<br/>a partir da matriz densidade"]
    A -- "Orbitais da PDOS" --> E[".win: begin projections / random /<br/>uma linha por espécie (Hg: s,d) /<br/>end projections<br/>pw2wan.in sem chaves scdm"]
```

- **Aleatórias**: o bloco `random` do modelo. Não pede nada, mas com muitas funções a minimização cai em mínimos locais com
  facilidade; confira sempre a [convergência](quality.md#convergence).
- **SCDM** (colunas selecionadas da matriz densidade): as projeções iniciais saem dos próprios estados do NSCF, sem
  escolher orbitais à mão. O método foi estendido a bandas emaranhadas por
  [Damle e Lin (2018)](https://arxiv.org/abs/1703.06958) e está no Wannier90 3
  ([Pizzi et al., 2020](https://doi.org/10.1088/1361-648X/ab51ff)), que exige `auto_projections` no `.win`. O
  desemaranhamento, as janelas e o `num_wann` (contado na PDOS) continuam como antes.
- **Orbitais da PDOS**: o bloco `projections` recebe os orbitais que a PDOS mostra na janela externa, uma linha por
  espécie, sem digitá-los. Detalhes [abaixo](#pdos-orbitals).

## O peso de cada estado

Com `scdm_entanglement = 'erfc'`, o `pw2wannier90.x` pesa cada estado pela energia ε dele (em eV, na escala dos
autovalores e das janelas, **não** relativa ao E_F):

$$
f(\varepsilon) = \tfrac{1}{2}\,\mathrm{erfc}\!\left(\frac{\varepsilon - \mu}{\sigma}\right).
$$

Estados bem abaixo de μ pesam 1 e os bem acima pesam 0; σ é a largura da transição. Escolher μ e σ à mão pede
conhecer onde os estados deixam de ser descritos por orbitais atômicos. A regra de
[Vitale et al. (2020)](https://doi.org/10.1038/s41524-020-0312-y) faz isso a partir da **projetabilidade** de cada
estado, a fração dele que está no espaço dos orbitais atômicos A do pseudopotencial:

$$
p_{n\mathbf{k}} = \langle \psi_{n\mathbf{k}} \rvert\, P_A \,\lvert \psi_{n\mathbf{k}} \rangle ,
$$

que o `projwfc.x` imprime. A projetabilidade é próxima de 1 nos estados de valência e cai a 0 nos estados de energia alta
(tipo elétron livre). O ajuste de $\tfrac{1}{2}\mathrm{erfc}\big((\varepsilon-\mu_{fit})/\sigma_{fit}\big)$ a esses pontos, por
mínimos quadrados, dá

$$
\mu = \mu_{fit} - 3\,\sigma_{fit}, \qquad \sigma = \sigma_{fit}
$$

(eqs. 16, 22 e 23 do artigo). O deslocamento de 3σ faz o peso ser $\tfrac12\mathrm{erfc}(3) \approx 10^{-5}$ onde a
projetabilidade começa a cair, de modo que só estados bem descritos pesam de fato.

## Quando o Lain usa a regra

```mermaid
flowchart TD
    A["SCDM escolhido"] --> B{"μ e σ digitados?"}
    B -- sim --> Z["usa os digitados"]
    B -- não --> C{"pasta de PDOS com as<br/>projetabilidades do projwfc.x?"}
    C -- não --> Y["pede os dois valores"]
    C -- sim --> D["ajusta a erfc a p_nk de todos os estados"]
    D --> E{"1. o ajuste converge<br/>com σ_fit > 0?"}
    E -- não --> Y
    E -- sim --> F{"2. μ_fit entre a menor e a<br/>maior energia dos estados?"}
    F -- não --> Y
    F -- sim --> G{"3. a média de p_nk no<br/>último 1 eV é menor que 0.1?"}
    G -- não --> Y
    G -- sim --> H["μ = μ_fit − 3 σ_fit<br/>σ = σ_fit"]
```

A condição 3 é a que mais pesa: o ajuste só é uma interpolação, e não uma extrapolação, se o NSCF da PDOS chegar aos
estados que os orbitais atômicos já não descrevem. Num NSCF curto demais, a projetabilidade ainda é alta no topo e a regra
daria um μ abaixo da banda de condução, que ficaria de fora. Quando alguma condição falha, uma nota sob o campo de μ diz a
primeira razão e os dois valores são pedidos: digite-os, ou refaça a PDOS com mais bandas. Um σ igual a zero ou negativo
deixa **Criar** desabilitado, porque o `pw2wannier90.x` para com ele.

O `geracao.md` registra os valores usados, de onde vieram, o ajuste da projetabilidade e, quando a regra não valeu, por quê.

## Os orbitais da PDOS {#pdos-orbitals}

Com **Orbitais da PDOS**, o Lain lê a pasta de PDOS na janela externa em vigor (`dis_win_min` a `dis_win_max`) com a
mesma conta do `num_wann` ([Janelas de energia e `num_wann`](windows.md)): a fração dos estados da janela em cada
arquivo de projeção, e o limiar de 1 %. Daí:

- uma **espécie** entra com um orbital `l` quando **algum** átomo dela o tem com 1 % ou mais; dois `wfc` do mesmo `l`
  (um `5s` de semicaroço e um `6s`) dão um `s` só;
- o `.win` recebe, depois de `random`, uma linha por espécie, na ordem do `atoms_cart` e com os orbitais na ordem s, p,
  d, f:

```
begin projections
random
O: p
Hg: d
end projections
```

- sob o rádio, uma tabela somente leitura mostra cada espécie e orbital, o "% da janela" (o maior entre os átomos dela) e
  quantas funções dá: 2l+1 vezes o número de átomos da espécie no `atoms_cart`, porque o Wannier90 põe `Hg: d` em todo
  átomo `Hg`. Se só alguns átomos da espécie passam do limiar, um aviso diz quantos;
- o `num_wann` automático passa a ser a soma da tabela. Esta contagem é **por espécie** e pode diferir da contagem por
  átomo, que continua valendo com os outros dois métodos.

O `random` fica **sempre** na primeira linha do bloco, o único lugar em que o Wannier90 o lê. Com um `num_wann` digitado
maior que a soma, ele completa o resto com gaussianas s de centro aleatório, e a janela diz quantas funções ficam
aleatórias. Um `num_wann` menor que a soma deixa **Criar** desabilitado: o Wannier90 não confere esse caso e o
resultado não teria sentido.

O método pede a pasta de PDOS. Ele fica desligado, com o motivo na dica, quando a PDOS tem spin-órbita (projeções com
`j`). Uma janela sem estados na PDOS, ou sem orbital acima de 1 %, é erro: mude a janela ou o método. A espécie é o nome
da PDOS e precisa existir entre os rótulos do `atoms_cart`. O `geracao.md` registra o método, a tabela e quantas funções
ficam aleatórias.

## Qual escolher

| | Aleatórias | SCDM | Orbitais da PDOS |
|---|---|---|---|
| Esforço | nenhum | uma PDOS com bandas suficientes, ou μ e σ digitados | uma PDOS sem spin-órbita |
| Risco | mínimo local, sobretudo com muitas funções | μ e σ mal escolhidos; um NSCF curto na PDOS | uma janela larga demais traz orbitais demais |
| Depois de rodar | confira a convergência e a localização | idem: o SCDM é só o ponto de partida | idem |

Em todos os casos, o resultado só vale depois de conferir os avisos do `.wout` nas figuras
([Como confiar num resultado](quality.md)): o SCDM melhora o ponto de partida, mas o `wannier90.x` ainda precisa
convergir.

Código: `core/calc_create/wannier/scdm.py` e `core/calc_create/types/wannier90_scdm.py`; as projetabilidades são lidas por
`core/qe/projectability.py`. Os orbitais da PDOS: `core/calc_create/wannier/orbitals.py` e
`core/calc_create/types/wannier90_orbitals.py`.
