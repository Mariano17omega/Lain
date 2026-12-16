"""The description of each figure in the exported document (spec 146 R5): what it shows, what to
expect and how to read it, in one or two paragraphs of Markdown. General texts: they say nothing of
the numbers of the calculation drawn. The Wannier90 figures have theirs in ``wannier90/``.
"""

from __future__ import annotations

from ...i18n import _

BANDS = _(
    """O gráfico mostra as energias dos estados eletrônicos ao longo de um caminho entre pontos de alta simetria da zona de Brillouin; cada linha é uma banda. Na referência padrão, o zero da energia é o nível de Fermi, $E_F$, que num isolante ou semicondutor fica no meio do gap.

Num metal, há bandas que cruzam o zero. Num isolante ou semicondutor, há um intervalo sem estados entre o topo da valência e o fundo da condução: o gap é direto quando os dois estão no mesmo ponto k, e indireto quando não. Uma banda plana indica estados localizados e massa efetiva alta; uma banda dispersa, estados deslocalizados e massa efetiva baixa. O gap lido aqui é o do caminho mostrado, e o menor gap do cristal pode estar fora dele. Com funcionais como o PBE, ele costuma sair menor que o experimental."""
)

PDOS = _(
    """O gráfico separa a densidade de estados eletrônicos (DOS) nas contribuições das espécies e dos orbitais atômicos. A altura de uma curva diz quantos estados daquele tipo há por unidade de energia. Na referência padrão, o zero é o nível de Fermi, $E_F$, que num isolante ou semicondutor fica no meio do gap: os estados à esquerda estão ocupados, e os à direita, vazios.

Os picos logo abaixo do gap mostram quais átomos e orbitais formam o topo da valência, e os logo acima, o fundo da condução. Uma DOS diferente de zero em $E_F$ é a assinatura de um metal. Contribuições de átomos vizinhos que aparecem juntas, com a mesma forma e na mesma energia, sugerem hibridização, isto é, uma ligação com caráter covalente; contribuições bem separadas sugerem um caráter mais iônico. A soma das projeções fica um pouco abaixo da DOS total, porque os orbitais atômicos não descrevem toda a carga (*spilling*): a diferença não é um erro de leitura."""
)

RELAX = _(
    """O gráfico acompanha a otimização da estrutura, passo a passo: quanto a energia muda de um passo para o outro e quanta força resta sobre os átomos. Numa otimização com a célula livre (`vc-relax`), a energia dá lugar à entalpia, e a figura pode mostrar também a pressão e o volume.

Espera-se que a variação da energia e a força caiam, nem sempre a cada passo, até ficarem abaixo dos critérios do input, marcados pelas linhas tracejadas: a estrutura só está relaxada quando as duas passam do critério. Num `vc-relax`, a pressão também precisa chegar à faixa em torno da pressão alvo, e o volume para de mudar. Subidas isoladas são normais, quando o algoritmo testa um passo grande demais. Oscilações que não diminuem pedem revisão: forças mal convergidas em cada SCF, estrutura inicial ruim ou energia de corte baixa. O resultado é um mínimo local, que não é necessariamente a estrutura de menor energia."""
)

SCF = _(
    """O gráfico mostra como o ciclo autoconsistente (SCF) chega à solução: a precisão estimada da energia total em cada iteração e quanto a energia muda de uma iteração para a outra. Num cálculo com spin, há também a magnetização da célula.

Espera-se que a precisão estimada caia várias ordens de grandeza até ficar abaixo do `conv_thr`, a linha tracejada, quando o cálculo termina. Uma curva que oscila ou fica parada indica um problema na mistura da densidade: costuma ajudar reduzir o `mixing_beta`, trocar o `mixing_mode` (`local-TF` em superfícies e sistemas pouco homogêneos) ou, num metal, rever o smearing. Uma magnetização que ainda muda nas últimas iterações diz que o estado magnético não se firmou. Um SCF convergido não garante que a malha de pontos k e a energia de corte sejam suficientes: isso pede testes à parte."""
)

CONVERGENCE = _(
    """O gráfico mostra a energia total do mesmo sistema, calculada várias vezes com uma só mudança: a energia de corte das ondas planas, `ecutwfc`, ou a malha de pontos k. O painel de baixo mostra quanto a energia muda de um cálculo para o seguinte.

Espera-se que a energia pare de mudar a partir de certo valor: a linha tracejada marca o ponto em que isso acontece, para a tolerância escolhida, e esse é o menor valor que vale a pena usar nos cálculos seguintes. Com a energia de corte, a energia total costuma só descer, porque uma base maior descreve melhor as funções de onda. Com a malha, ela pode subir e descer antes de se firmar, e um passo pequeno isolado não prova nada. O critério compara cada ponto com o anterior: muitos passos pequenos ainda podem somar uma diferença maior que a tolerância. Uma energia total convergida também não garante a convergência das forças, da pressão ou do gap. Diferenças de energia entre estruturas parecidas costumam convergir antes da energia total."""
)
