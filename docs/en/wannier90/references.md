# References

The papers this section rests on, with public links. "Open" means the full text can be read without a subscription (the
arXiv preprint or the publisher's open-access version); "subscription" means only the abstract is public.

!!! note "Equation numbering"
    A preprint may differ from the published version in text details and in the numbering of the equations. When a page
    cites "eq. N", it refers to the **arXiv preprint**, except for Vitale et al. (2020), whose publisher version is open.

## Wannier functions, disentanglement and interpolation

| Reference | Access | Where it is used |
|---|---|---|
| N. Marzari, D. Vanderbilt, *Maximally localized generalized Wannier functions for composite energy bands*, Phys. Rev. B **56**, 12847 (1997). [arXiv:cond-mat/9707145](https://arxiv.org/abs/cond-mat/9707145) · [DOI](https://doi.org/10.1103/PhysRevB.56.12847) | open (arXiv) | [Create the calculation](create.md) |
| I. Souza, N. Marzari, D. Vanderbilt, *Maximally localized Wannier functions for entangled energy bands*, Phys. Rev. B **65**, 035109 (2001). [arXiv:cond-mat/0108084](https://arxiv.org/abs/cond-mat/0108084) · [DOI](https://doi.org/10.1103/PhysRevB.65.035109) | open (arXiv) | [Windows](windows.md), [Bands](fig-bands.md), [Quality](quality.md) |
| N. Marzari, A. A. Mostofi, J. R. Yates, I. Souza, D. Vanderbilt, *Maximally localized Wannier functions: Theory and applications*, Rev. Mod. Phys. **84**, 1419 (2012). [arXiv:1112.5411](https://arxiv.org/abs/1112.5411) · [DOI](https://doi.org/10.1103/RevModPhys.84.1419) | open (arXiv) | [Overview](index.md), [Projections](projections.md), [Quality](quality.md) |
| J. R. Yates, X. Wang, D. Vanderbilt, I. Souza, *Spectral and Fermi surface properties from Wannier interpolation*, Phys. Rev. B **75**, 195121 (2007). [arXiv:cond-mat/0702554](https://arxiv.org/abs/cond-mat/0702554) · [DOI](https://doi.org/10.1103/PhysRevB.75.195121) | open (arXiv) | [Bands](fig-bands.md), [Seebeck, σ, σS and K](fig-transport.md), [Quality](quality.md) |
| G. Pizzi et al., *Wannier90 as a community code: new features and applications*, J. Phys.: Condens. Matter **32**, 165902 (2020). [DOI](https://doi.org/10.1088/1361-648X/ab51ff) | open (publisher) | [Projections](projections.md) |

## Automatic projections (SCDM)

| Reference | Access | Where it is used |
|---|---|---|
| A. Damle, L. Lin, *Disentanglement via entanglement: a unified method for Wannier localization*, Multiscale Model. Simul. **16**, 1392 (2018). [arXiv:1703.06958](https://arxiv.org/abs/1703.06958) | open (arXiv) | [Projections](projections.md) |
| V. Vitale, G. Pizzi, A. Marrazzo, J. R. Yates, N. Marzari, A. A. Mostofi, *Automated high-throughput Wannierisation*, npj Comput. Mater. **6**, 66 (2020). [DOI](https://doi.org/10.1038/s41524-020-0312-y) | open (publisher) | [Projections](projections.md) |

## Transport: BoltzWann, BoltzTraP and the relaxation time

| Reference | Access | Where it is used |
|---|---|---|
| G. Pizzi, D. Volja, B. Kozinsky, M. Fornari, N. Marzari, *BoltzWann: A code for the evaluation of thermoelectric and electronic transport properties with a maximally-localized Wannier functions basis*, Comput. Phys. Commun. **185**, 422 (2014). [arXiv:1305.1587](https://arxiv.org/abs/1305.1587) · [DOI](https://doi.org/10.1016/j.cpc.2013.09.015) | open (arXiv) | [Windows](windows.md), [Seebeck, σ, σS and K](fig-transport.md), [κ_e, PF and ZT](fig-derived.md), [DOS](fig-dos.md) |
| G. K. H. Madsen, D. J. Singh, *BoltzTraP. A code for calculating band-structure dependent quantities*, Comput. Phys. Commun. **175**, 67 (2006). [arXiv:cond-mat/0602203](https://arxiv.org/abs/cond-mat/0602203) · [DOI](https://doi.org/10.1016/j.cpc.2006.03.007) | open (arXiv) | [τ](fig-transport.md#tau) |
| G. K. H. Madsen, J. Carrete, M. J. Verstraete, *BoltzTraP2, a program for interpolating band structures and calculating semi-classical transport coefficients*, Comput. Phys. Commun. **231**, 140 (2018). [arXiv:1712.07946](https://arxiv.org/abs/1712.07946) · [DOI](https://doi.org/10.1016/j.cpc.2018.05.010) | open (arXiv) | [τ](fig-transport.md#tau) |
| F. Ricci et al., *An ab initio electronic transport database for inorganic materials*, Sci. Data **4**, 170085 (2017). [DOI](https://doi.org/10.1038/sdata.2017.85) | open (publisher) | [τ](fig-transport.md#tau) |
| A. M. Ganose et al., *Efficient calculation of carrier scattering rates from first principles*, Nat. Commun. **12**, 2222 (2021). [DOI](https://doi.org/10.1038/s41467-021-22440-5) | open (publisher) | [τ](fig-transport.md#tau), [Quality](quality.md#limits) |
| J. Bardeen, W. Shockley, *Deformation potentials and mobilities in non-polar crystals*, Phys. Rev. **80**, 72 (1950). [DOI](https://doi.org/10.1103/PhysRev.80.72) | subscription | [τ](fig-transport.md#tau) |

## Lattice thermal conductivity (Slack)

| Reference | Access | Where it is used |
|---|---|---|
| C. Toher et al., *High-throughput computational screening of thermal conductivity, Debye temperature, and Grüneisen parameter using a quasiharmonic Debye model*, Phys. Rev. B **90**, 174107 (2014). [arXiv:1407.7789](https://arxiv.org/abs/1407.7789) · [DOI](https://doi.org/10.1103/PhysRevB.90.174107) | open (arXiv) | [κ_L](fig-kappa-l.md#model) |
| C. Toher et al., *Combining the AFLOW GIBBS and elastic libraries to efficiently and robustly screen thermomechanical properties of solids*, Phys. Rev. Materials **1**, 015401 (2017). [arXiv:1611.05714](https://arxiv.org/abs/1611.05714) · [DOI](https://doi.org/10.1103/PhysRevMaterials.1.015401) | open (arXiv) | [κ_L](fig-kappa-l.md#averages) |
| G. A. Slack, *The thermal conductivity of nonmetallic crystals*, Solid State Phys. **34**, 1 (1979) (book chapter, Academic Press). | subscription | [κ_L](fig-kappa-l.md#validity) |
| D. T. Morelli, G. A. Slack, *High lattice thermal conductivity solids*, in *High Thermal Conductivity Materials* (Springer, 2006), pp. 37–68. [DOI](https://doi.org/10.1007/0-387-25100-6_2) | subscription | [κ_L](fig-kappa-l.md#model) |
| C. L. Julian, *Theory of heat conduction in rare-gas crystals*, Phys. Rev. **137**, A128 (1965). [DOI](https://doi.org/10.1103/PhysRev.137.A128) | subscription | [κ_L](fig-kappa-l.md#model) |
| O. L. Anderson, *A simplified method for calculating the Debye temperature from elastic constants*, J. Phys. Chem. Solids **24**, 909 (1963). [DOI](https://doi.org/10.1016/0022-3697(63)90067-2) | subscription | [κ_L](fig-kappa-l.md#averages) |
| V. N. Belomestnykh, *The acoustical Grüneisen constants of solids*, Tech. Phys. Lett. **30**, 91 (2004). [DOI](https://doi.org/10.1134/1.1666949); V. N. Belomestnykh, E. P. Tesleva, Tech. Phys. **49**, 1098 (2004) | subscription | [κ_L](fig-kappa-l.md#model) |

## Manual and tutorials

- Wannier90 manual and tutorials: <https://wannier90.readthedocs.io>. The parameters `dis_num_iter`, `conv_window`,
  `auto_projections` and `boltz_*`, and [tutorial 16](https://wannier90.readthedocs.io/en/latest/tutorials/tutorial_16/)
  (transport with BoltzWann).
