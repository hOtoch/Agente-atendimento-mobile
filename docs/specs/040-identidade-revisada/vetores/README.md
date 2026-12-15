# Vetores do logo (reconstrução provisória)

O designer mandou só PNG. Até chegarem os SVGs originais, estes arquivos são a reconstrução usada pela EQ-279
(decisão do dono, 2026-12-15). Quando o designer mandar os vetores, eles substituem estes arquivos e os
caminhos em `marca.tsx` e `icon.svg` são trocados (EQ-285, sem mudar a API dos componentes).

| Arquivo | O quê |
|---|---|
| `simbolo.svg` | Anel cortado + lente, gradiente Purple → Axis Cyan |
| `logotipo.svg` | "EquAItor": letras em `currentColor`, "AI" em gradiente |
| `logotipo-registro.svg` | O mesmo, com o ® |
| `gerar.py` | Gera os três a partir da Axiforma Medium (`../fontes/axiforma-medium.woff2`) |
| `comparacao.png` | Original (em cima) × reconstrução (embaixo) |

Como foi feito: o símbolo é geometria medida no PNG (anel e lente em arcos de círculo); o logotipo é a
Axiforma Medium com cada letra encaixada na caixa medida no PNG (o designer esticou a fonte ~26% na horizontal).
Coincidência de pixels com o PNG: símbolo 97%, letras de 89% a 97%. Diferenças conhecidas: bordas de 1 px,
pontas do "E" e do "u" e a direção exata do gradiente.
