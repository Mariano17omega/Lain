# DOS do BoltzWann

A figura mostra a densidade de estados das bandas **interpoladas** pelo Wannier90, em estados/eV/célula (já com o fator de
spin), e, com a pasta de PDOS, a DOS total do `projwfc.x` na mesma escala. Comparar as duas é um teste direto de que a
interpolação não inventa estados.

## Arquivos lidos

- `<seed>_boltzdos.dat`: a DOS do BoltzWann, a largura do alargamento e o volume da célula (no cabeçalho);
- a saída do `projwfc.x` da **pasta de PDOS**: a DOS total `pdos_tot`, o E_F e o `degauss` (em Ry).

## O que cada curva é

**BoltzWann.** O `postw90.x` soma, na malha `kmesh`, uma gaussiana de largura fixa $w$ em cada autovalor interpolado
($w$ = `boltz_dos_smr_fixed_en_width` = 0.03 eV no `.win` gerado, passo de 0.01 eV):

$$
g(E) = \frac{g_s}{N_k} \sum_{n\mathbf{k}} \delta_w\!\left(E - \varepsilon_{n\mathbf{k}}\right),
\qquad g_s = 2 \ (\texttt{num\_elec\_per\_state}).
$$

Com $g_s = 2$, a integral de g(E) é $2 \times$ `num_wann`: o diagnóstico da figura confere esse número
([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)).

**projwfc.** A DOS total do `projwfc.x` é a dos estados do DFT na malha do NSCF da pasta de PDOS, com o alargamento
gaussiano dela, `degauss` (em Ry). Se a saída não trouxer o `degauss`, o Lain usa 0.01 Ry e diz isso.

## Por que a DOS do BoltzWann é alargada

As duas gaussianas têm larguras diferentes. Escritas na forma $e^{-x^2}/\sqrt\pi$ com $x = \Delta E / \text{largura}$, os
desvios padrão são

$$
\sigma_{qe} = \frac{\mathrm{degauss}\cdot \mathrm{Ry}}{\sqrt 2}, \qquad \sigma_{bw} = \frac{w}{\sqrt 2},
\qquad \sigma_{extra} = \sqrt{\sigma_{qe}^2 - \sigma_{bw}^2}
$$

(com Ry = 13.6057 eV). Como gaussianas somam as variâncias quando convolvidas, convolver a DOS do BoltzWann com uma
gaussiana de $\sigma_{extra}$ dá uma curva tão larga quanto a do `projwfc.x`. Se $\sigma_{qe} \le \sigma_{bw}$, não há o que
acrescentar e a curva fica como está.

```mermaid
flowchart TD
    A["degauss do projwfc.x (Ry)<br/>0.01 Ry se não houver"] --> B["σ_qe = degauss · Ry / √2"]
    C["largura w do BoltzWann (eV)<br/>no cabeçalho do _boltzdos"] --> D["σ_bw = w / √2"]
    B --> E["σ_extra = √(σ_qe² − σ_bw²)"]
    D --> E
    E --> F["convolve a DOS do BoltzWann<br/>com uma gaussiana de σ_extra"]
    F --> G["curva BoltzWann alargada,<br/>comparável à do projwfc"]
    G --> H["∫DOS em cada gap do DFT"]
```

A figura desenha três curvas: a do BoltzWann (como saiu), a do `projwfc.x` (tracejada) e a do BoltzWann alargada.

## A integral dentro de um gap {#gap-integral}

Um gap do DFT ([como ele é definido](fig-bands.md#gaps)) não deve ter estados. Para cada gap $[a, b]$, o diagnóstico integra a
DOS em $[a + 3\sigma,\; b - 3\sigma]$, deixando de fora 3σ de cauda do alargamento em cada borda (com o σ de cada curva; um
gap mais estreito que 6σ não é integrado):

$$
N_{gap} = \int_{a+3\sigma}^{b-3\sigma} g(E)\, dE .
$$

A do `projwfc.x` deve ser praticamente zero. Se a do BoltzWann é claramente maior, a interpolação tem estados onde o DFT
não tem: é o sintoma da banda espúria descrita em [Bandas DFT × Wannier90](fig-bands.md#comparison) e em
[Como confiar num resultado](quality.md#spurious), e o transporte com μ nesse gap não vale.

!!! warning "Cada curva usa o E_F da própria pasta"
    A DOS do BoltzWann é deslocada pelo E_F da pasta do Wannier90 e a do `projwfc.x` pelo da pasta de PDOS (o do NSCF dela,
    senão o do SCF). Se os dois diferirem, as curvas aparecem deslocadas entre si; confira as linhas de E_F do diagnóstico.

## Onde ajustar

Janela de energia, mostrar a DOS do `projwfc.x`, cores e estilo: [Gráficos ▸ Wannier90](../plots/wannier90.md).

Código: `core/calculations/wannier90/render_bands.py` (`dos_curves`, `draw_dos`), `core/analysis/dos_compare.py`
(`gaussian_sigmas`, `broaden`, `gap_integral`) e `core/qe/wannier90/boltzwann.py` (`read_boltzdos`).
