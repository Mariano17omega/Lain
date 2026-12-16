# Teste de convergência

Energia total do mesmo SCF para vários valores de `ecutwfc` ou várias malhas de k-points, e o ponto a partir do qual ela
para de mudar. Abre na pasta do teste, a que o [Criar cálculo](../create-calc/convergence.md) monta ou outra com a mesma
forma:

- `outputs/` com pelo menos dois SCFs terminados do mesmo sistema (átomos, célula, elétrons e smearing), em que só os
  cortes mudam, ou só a malha;
- `inputs/` com o input de mesmo nome de cada saída. O teste de malhas precisa dele, porque o `pw.x` não imprime a malha.

Os valores vêm do conteúdo dos arquivos, nunca do nome. Se os cortes e a malha mudam juntos, a pasta não é reconhecida.

## A figura

- **Energia total**: um ponto por SCF convergido. O `ecutwfc` é um eixo numérico; as malhas são textos igualmente
  espaçados, em ordem de n1·n2·n3. Os deslocamentos só aparecem se alguma malha tem um diferente de zero.
- **|ΔE|**: a diferença entre cada ponto e o anterior, em escala log.

Um SCF que não terminou ou não convergiu fica de fora, com um aviso. Também fica a saída idêntica a uma de
`previous_series_N/outputs/`: é a cópia local de uma série que o [script moveu](../create-calc/convergence.md). Dá para plotar com o job ainda rodando: gere o gráfico
de novo quando houver mais pontos.

## A linha de convergência

O ponto convergido é o primeiro a partir do qual **todas** as diferenças seguintes cabem na tolerância: um passo pequeno
seguido de um grande não conta. A linha tracejada de cima fica na energia desse ponto, e a legenda diz qual é. A de baixo
fica na tolerância. Se a última diferença ainda passa dela, a legenda diz que o teste não convergiu.

O critério compara cada ponto só com o anterior. Passos pequenos podem se somar: confira também quanto a energia ainda
muda do ponto convergido até o último.

## Ajustes

| Campo | Começa em |
|---|---|
| **Tolerância \|ΔE\| (Ry)** | 0.001, da energia total da célula |
| **Linha de convergência** | ligada; controla as duas linhas |
| **Painel \|ΔE\|** | ligado |

Há também os limites do `ecutwfc` e as cores. A exportação escreve um CSV com o valor variado, a energia e o ΔE com sinal.

Código: `core/calculations/convergence/`.
