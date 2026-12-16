"""The description of each Wannier90 figure in the exported document (spec 146 R5), by ``kind``; see
``../explanations.py``. The physics follows the user guide's Wannier90 section.
"""

from __future__ import annotations

from ....i18n import _

# What every figure against the chemical potential, or against T, says of its own axis.
_AGAINST_MU = _(
    """O eixo horizontal é o potencial químico $\\mu$, medido a partir do nível de Fermi: movê-lo para a esquerda equivale a dopar o material com buracos, e para a direita, com elétrons. As faixas cinzas são os gaps do DFT, quando conhecidos."""
)
_AGAINST_T = _(
    """O eixo horizontal é a temperatura, com o potencial químico $\\mu$ fixo na energia indicada, medida a partir do nível de Fermi."""
)
_TAU = _(
    """O valor absoluto é proporcional ao tempo de relaxação $\\tau$ adotado no cálculo, que não é um resultado: compare formas, direções e temperaturas, e só compare valores com um experimento se $\\tau$ tiver base física."""
)
_CONSTANT_TAU = _(
    """Como $\\tau$ é constante nesta aproximação, a curva reflete só a ocupação dos estados; o aumento do espalhamento pelas vibrações da rede com a temperatura não aparece nela."""
)


def _join(*sentences: str) -> str:
    return " ".join(sentences)


EXPLANATIONS = {
    "w90_bands": _(
        """O gráfico põe as bandas interpoladas pelo Wannier90 (linhas) sobre as do DFT (círculos), no mesmo caminho da zona de Brillouin. A faixa sombreada é a janela congelada, onde a interpolação deve reproduzir o DFT. A figura serve para decidir se as funções de Wannier são boas o bastante, antes de confiar no transporte, que usa a mesma interpolação.

Dentro da janela congelada, linhas e círculos devem coincidir. Fora dela, desvios são esperados, porque ali as bandas são combinações dos estados da janela externa. Um × marca um estado do Wannier90 sem par no DFT: dentro de um gap, ele indica uma banda espúria, e o transporte com o potencial químico ali não é confiável. Um quadrado vazio marca um estado do DFT que a interpolação não reproduziu dentro da janela congelada, e pede malha mais fina ou outras projeções. Um deslocamento igual em todas as bandas costuma vir de níveis de Fermi diferentes nos dois cálculos."""
    ),
    "w90_dos": _(
        """O gráfico mostra a densidade de estados (DOS) das bandas interpoladas pelo Wannier90, calculada pelo BoltzWann, e, quando há a pasta de PDOS, a DOS total do DFT (`projwfc.x`) na mesma escala. Comparar as duas testa se a interpolação reproduz os estados do DFT sem inventar outros.

Dentro da janela congelada, a curva do BoltzWann alargada deve acompanhar a do DFT. Num gap do DFT, a DOS precisa ser nula: um pico ali indica estados espúrios, e o transporte com o potencial químico nesse gap não vale. Acima da janela congelada, a curva do Wannier90 costuma cair antes da do DFT, porque o número de funções de Wannier é finito; isso só importa se o potencial químico de interesse chegar perto dessa região."""
    ),
    "w90_seebeck": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra o coeficiente Seebeck, $S$: a tensão elétrica que uma diferença de temperatura produz no material, com o circuito aberto."""
                ),
                _AGAINST_MU,
            ),
            _(
                """O sinal de $S$ diz que portador domina: positivo para buracos, perto da banda de valência, e negativo para elétrons, perto da de condução. Espera-se $|S|$ grande perto das bordas do gap, com troca de sinal dentro dele, e pequeno dentro das bandas, onde o material se comporta como um metal. Com a temperatura mais alta, os máximos dentro do gap diminuem, porque elétrons e buracos se compensam. $S$ não depende do tempo de relaxação adotado, e por isso é a grandeza mais segura para comparar com um experimento. No meio de um gap largo e a baixa temperatura, $S$ é a razão entre dois números quase nulos: leia-o perto das bordas."""
            ),
        )
    ),
    "w90_sigma": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra a condutividade elétrica, $\\sigma$, por componente do tensor."""
                ),
                _AGAINST_MU,
            ),
            _join(
                _(
                    """Espera-se que $\\sigma$ caia ordens de grandeza dentro de um gap, onde não há portadores, e cresça quando $\\mu$ entra numa banda; bandas mais dispersas conduzem mais. Componentes muito diferentes entre si mostram anisotropia, comum em materiais em camadas."""
                ),
                _TAU,
            ),
        )
    ),
    "w90_sigma_s": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra o produto $\\sigma S$, que mede a corrente elétrica produzida por um gradiente de temperatura com os contatos em curto-circuito."""
                ),
                _AGAINST_MU,
            ),
            _join(
                _(
                    """O sinal tem a mesma leitura que o de $S$: positivo onde os buracos dominam, negativo onde dominam os elétrons. Ao contrário de $S$, $\\sigma S$ vai a zero dentro do gap, porque não há portadores para levar a corrente, e tem os seus extremos perto das bordas das bandas, onde $S$ e $\\sigma$ são apreciáveis ao mesmo tempo. Por isso ele é uma leitura mais segura que $S$ dentro de um gap."""
                ),
                _TAU,
            ),
        )
    ),
    "w90_k": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra o coeficiente $K$ do BoltzWann: o fluxo de calor levado pelos elétrons por gradiente de temperatura, com o campo elétrico nulo. Ele não é a condutividade térmica eletrônica $\\kappa_e$, que se mede sem corrente elétrica."""
                ),
                _AGAINST_MU,
            ),
            _join(
                _(
                    """$K$ acompanha a condutividade elétrica: cresce dentro das bandas e cai no gap. Ele é sempre maior ou igual a $\\kappa_e$, e os dois quase coincidem num metal, onde $S$ é pequeno; a diferença entre eles é o que o efeito termoelétrico aproveita. A condução de calor pela rede não está incluída."""
                ),
                _TAU,
            ),
        )
    ),
    "w90_kappa_e": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra a condutividade térmica eletrônica, $\\kappa_e$: o calor levado pelos elétrons por gradiente de temperatura quando não passa corrente elétrica. É ela que entra na figura de mérito $ZT$."""
                ),
                _AGAINST_MU,
            ),
            _join(
                _(
                    """Dentro de uma banda, $\\kappa_e$ segue a condutividade elétrica, como diz a lei de Wiedemann-Franz ($\\kappa_e \\approx L\\,\\sigma\\,T$). Perto do gap essa proporção deixa de valer. Num bom termoelétrico interessa $\\kappa_e$ baixa, mas ela cai junto com $\\sigma$. Em semicondutores e isolantes, a rede costuma conduzir mais calor que os elétrons, e essa parte não está aqui."""
                ),
                _TAU,
            ),
        )
    ),
    "w90_pf": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra o fator de potência, $S^{\\mathsf T}\\sigma S$ (ou $S^2\\sigma$, num material isotrópico), que mede quanta potência elétrica o material pode dar para uma mesma diferença de temperatura."""
                ),
                _AGAINST_MU,
            ),
            _join(
                _(
                    """Ele é um compromisso: mais portadores aumentam $\\sigma$ e diminuem $|S|$. Por isso o máximo fica perto da borda de uma banda, e não no meio do gap nem bem dentro dela. A posição do máximo indica a dopagem mais promissora, e os dois lados do gap dizem se o material é melhor com buracos ou com elétrons. A posição do máximo não depende de $\\tau$; a altura, sim."""
                ),
                _TAU,
            ),
        )
    ),
    "w90_zte": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra o $ZT$ eletrônico, $ZT_e$: a figura de mérito termoelétrica calculada como se só os elétrons conduzissem calor, em escala logarítmica."""
                ),
                _AGAINST_MU,
            ),
            _(
                """$ZT_e$ é um limite superior: a condução de calor pela rede sempre reduz o valor real. Ele não depende de $\\tau$, porque o fator de potência e $\\kappa_e$ dependem dele da mesma forma. Valores muito altos dentro do gap não indicam um bom termoelétrico: ali $\\sigma$ e $\\kappa_e$ são quase nulos, e o material não dá potência. Leia $ZT_e$ junto com o fator de potência, nas bordas das bandas."""
            ),
        )
    ),
    "w90_kappa_l": _(
        """O gráfico mostra a condutividade térmica da rede, $\\kappa_L$, contra a temperatura, estimada pelo modelo de Slack a partir das constantes elásticas. É o calor levado pelas vibrações dos átomos, que em semicondutores e isolantes costuma ser a maior parte.

A curva cai como $1/T$, porque o espalhamento entre fônons aumenta com a temperatura. Essa lei vale acima da temperatura de Debye acústica, $\\theta_a$: na faixa $T < \\theta_a$ a curva é uma extrapolação, que superestima $\\kappa_L$. O modelo dá a ordem de grandeza e a tendência, não um valor preciso, e usa uma média das direções: num material em camadas, a condução no plano e entre as camadas pode ser muito diferente dela. Defeitos, contornos de grão e superfícies reduzem ainda mais o valor medido."""
    ),
    "w90_zt": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra a figura de mérito termoelétrica total, $ZT$, que compara a potência elétrica que o material pode dar com todo o calor que ele conduz, pelos elétrons e pela rede."""
                ),
                _AGAINST_MU,
            ),
            _(
                """Quanto maior o $ZT$, melhor o termoelétrico; os materiais usados em dispositivos ficam perto de 1. O máximo aparece perto da borda de uma banda e indica a dopagem mais promissora. Ao contrário de $ZT_e$, o $ZT$ total vai a zero no gap, porque a rede conduz calor mesmo sem portadores. Ele depende do tempo de relaxação $\\tau$ adotado, porque a condução da rede não muda com $\\tau$, e da $\\kappa_L$ do modelo de Slack: use-o para comparar dopagens, direções e temperaturas, mais do que pelo valor absoluto."""
            ),
        )
    ),
    "w90_seebeck_t": "\n\n".join(
        (
            _join(
                _("""O gráfico mostra como o coeficiente Seebeck, $S$, muda com a temperatura."""),
                _AGAINST_T,
            ),
            _(
                """Com $\\mu$ dentro de uma banda, espera-se $|S|$ crescendo com a temperatura, quase em linha reta, como num metal. Com $\\mu$ no gap ou perto dele, $|S|$ passa por um máximo e depois cai, quando a temperatura excita portadores dos dois sinais, que se compensam. Uma troca de sinal diz que o portador dominante mudou. $S$ não depende do tempo de relaxação adotado."""
            ),
        )
    ),
    "w90_sigma_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como a condutividade elétrica, $\\sigma$, muda com a temperatura."""
                ),
                _AGAINST_T,
            ),
            _join(
                _(
                    """Com $\\mu$ no gap, $\\sigma$ cresce muito com a temperatura, porque mais portadores são excitados para as bandas. Com $\\mu$ dentro de uma banda, ela quase não muda."""
                ),
                _CONSTANT_TAU,
                _(
                    """Num metal real, $\\sigma$ cai com a temperatura; aqui, não. O valor absoluto é proporcional a $\\tau$."""
                ),
            ),
        )
    ),
    "w90_sigma_s_t": "\n\n".join(
        (
            _join(
                _("""O gráfico mostra como o produto $\\sigma S$ muda com a temperatura."""),
                _AGAINST_T,
            ),
            _join(
                _(
                    """O sinal diz que portador domina, como em $S$. O módulo tende a crescer com a temperatura, porque mais estados em torno de $\\mu$ participam da condução, e a queda ou a troca de sinal indica que elétrons e buracos passam a se compensar."""
                ),
                _CONSTANT_TAU,
                _("""O valor absoluto é proporcional a $\\tau$."""),
            ),
        )
    ),
    "w90_k_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como o coeficiente $K$ do BoltzWann, o fluxo de calor dos elétrons com o campo elétrico nulo, muda com a temperatura. Ele não é a condutividade térmica eletrônica $\\kappa_e$."""
                ),
                _AGAINST_T,
            ),
            _join(
                _(
                    """Com $\\mu$ dentro de uma banda, $K$ cresce quase em linha reta com a temperatura, como num metal. Com $\\mu$ no gap, o crescimento é muito mais rápido, porque depende dos portadores excitados."""
                ),
                _CONSTANT_TAU,
                _("""O valor absoluto é proporcional a $\\tau$."""),
            ),
        )
    ),
    "w90_kappa_e_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como a condutividade térmica eletrônica, $\\kappa_e$, muda com a temperatura."""
                ),
                _AGAINST_T,
            ),
            _join(
                _(
                    """Com $\\mu$ dentro de uma banda, $\\kappa_e$ cresce quase em linha reta com a temperatura, como diz a lei de Wiedemann-Franz ($\\kappa_e \\approx L\\,\\sigma\\,T$). Com $\\mu$ no gap, ela cresce rápido quando elétrons e buracos são excitados juntos e levam calor no mesmo sentido (condução bipolar). A condução pela rede não está incluída."""
                ),
                _CONSTANT_TAU,
                _("""O valor absoluto é proporcional a $\\tau$."""),
            ),
        )
    ),
    "w90_pf_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como o fator de potência, $S^{\\mathsf T}\\sigma S$, muda com a temperatura."""
                ),
                _AGAINST_T,
            ),
            _join(
                _(
                    """Ele costuma crescer com a temperatura enquanto um só tipo de portador domina, porque $|S|$ cresce, e parar de crescer ou cair quando elétrons e buracos se compensam. A temperatura do máximo indica a faixa de uso do material naquela dopagem."""
                ),
                _CONSTANT_TAU,
                _(
                    """Por isso o fator de potência em alta temperatura tende a sair superestimado, e o valor absoluto é proporcional a $\\tau$."""
                ),
            ),
        )
    ),
    "w90_zte_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como o $ZT$ eletrônico, $ZT_e$, muda com a temperatura, em escala logarítmica."""
                ),
                _AGAINST_T,
            ),
            _(
                """$ZT_e$ é um limite superior do $ZT$, porque ignora o calor conduzido pela rede, e não depende de $\\tau$. Com $\\mu$ dentro de uma banda, ele cresce com a temperatura, junto com $|S|$. Com $\\mu$ no gap, ele pode ser enorme a baixa temperatura, quando quase não há portadores, e cair depois: esse valor não indica um bom termoelétrico, porque o fator de potência ali é quase nulo."""
            ),
        )
    ),
    "w90_zt_t": "\n\n".join(
        (
            _join(
                _(
                    """O gráfico mostra como a figura de mérito total, $ZT$, muda com a temperatura, com o calor conduzido pelos elétrons e pela rede."""
                ),
                _AGAINST_T,
            ),
            _(
                """Espera-se que o $ZT$ cresça com a temperatura: o fator de potência aumenta, e a condução da rede, $\\kappa_L$, cai como $1/T$. O crescimento para quando portadores dos dois sinais são excitados e o coeficiente Seebeck diminui. Na faixa $T < \\theta_a$, a $\\kappa_L$ do modelo de Slack é superestimada, e o $ZT$ sai menor do que deveria. O valor absoluto depende do tempo de relaxação $\\tau$ adotado: use a figura para comparar dopagens e direções e para achar a faixa de temperatura mais promissora."""
            ),
        )
    ),
}
