# Validação da paleta — spec 018 (Equatorial Axis)

Issue #336. Mesmo método da spec 002: oklch convertido para sRGB, contraste WCAG e ΔE em OKLab (×100), em visão normal e sob simulação de protanopia e deuteranopia (Machado, Oliveira e Fernandes 2009, severidade 1; o pior dos dois entra na coluna "pior daltônico"). O cálculo está em `frontend/src/styles/tokens.test.ts` (roda no CI) e esta tabela foi gerada a partir dos valores de `tokens.css`.

A skill `dataviz` (`validate_palette.js`) foi rodada como conferência em `chart-1..4`, nos dois temas contra o `card` (claro `#FFFFFF`, escuro `#0F1624`): faixa de luminosidade, piso de croma, separação para daltonismo nos pares vizinhos, piso de visão normal e contraste de 3:1, tudo PASS (a faixa de luminosidade do escuro é 0,48 a 0,67; por isso as etapas e séries do escuro ficam entre L 0,52 e 0,67).

## Critérios

- Contraste ≥ 4,5:1: `brand` × `brand-foreground`, `foreground` × `background`/`card`, `muted-foreground` × `card`/`muted`, `ia` × `card`/`ia-muted` (e os textos sobre `primary` e `ia-muted`).
- Contraste ≥ 3:1: `ring` × `background`; cada `stage-*` e `chart-*` × `card`.
- ΔE ≥ 15 (visão normal) e ≥ 8 (pior daltônico) entre cada um de `eixo-de`, `eixo-ate`, `ia` e cada `stage-*` e `chart-1..4`; e entre pares vizinhos de `stage-*` e de `chart-*`.
- `warning` × `ia` e `warning` × `stage-*`: ΔE ≥ 15 em visão normal.

## Critérios relaxados

Nenhum: todos os pares passam nos dois temas. Os pares com menos folga: no escuro, `ia` × `stage-com-vendedor` com ΔE 15,0 (mínimo 15) e `stage-com-vendedor` × `stage-venda-fechada` com 8,1 sob daltonismo (mínimo 8); no claro, `ia` × `stage-interesse-qualificado` com 8,9 sob daltonismo. Passam, mas qualquer ajuste futuro nesses tokens deve rodar `tokens.test.ts`.

## Decisões que a validação forçou

- O azul 235 das etapas e do `chart-1` colidia com o ciano da marca, e o violeta 285 (`stage-interesse-qualificado`, `chart-3`) com o roxo. Saíram o violeta e o azul-ciano; entraram o **laranja** (`stage-interesse-identificado`, `chart-2`, matiz 55, livre porque a IA não usa mais o âmbar) e um **azul mais fundo e escuro** (`stage-interesse-qualificado`, `chart-1`, matiz 250, que se separa do ciano pela luminosidade).
- Ordem categórica dos gráficos: azul, laranja, rosa, verde, cinza (antes azul, laranja, violeta, verde, cinza). O rosa de `chart-3` é o mesmo de `stage-com-vendedor`.
- No escuro, azul e rosa vizinhos colapsavam sob daltonismo (ΔE 4 a 5): o rosa ficou claro (L 0,67) e o azul ficou fundo (L 0,52) para separar pela luminosidade.
- `warning` (amarelo), `success` e `danger` não mudaram; o amarelo continua separado do laranja e do roxo da IA.
- `ia` no claro é o roxo escurecido `#6D28D9` (a marca `#7C3AED` dá menos contraste sobre os fundos suaves da IA); no escuro é `#A78BFA`.
- `eixo-de` e `eixo-ate` são iguais nos dois temas (pontas do gradiente), então são comparados com as etapas de cada tema.
- A barra lateral usa literais (e não `var()`) porque ela vive em escopo escuro local; os valores de `:root` são os do escuro.

## Valores finais (hex aproximado do oklch de `tokens.css`)

| Token | Claro | Escuro |
|---|---|---|
| `eixo-de` | `#7C3AED` | `#7C3AED` |
| `eixo-ate` | `#04D4FF` | `#04D4FF` |
| `ia` | `#6E28D9` | `#A88BFA` |
| `warning` | `#EEC743` | `#F4E06A` |
| `stage-novo-contato` | `#6F7C8C` | `#7A8798` |
| `stage-interesse-identificado` | `#DE6F00` | `#DE6F00` |
| `stage-interesse-qualificado` | `#2266A4` | `#116BB5` |
| `stage-com-vendedor` | `#DB5FA1` | `#D76AA2` |
| `stage-venda-fechada` | `#258343` | `#3EAB5E` |
| `chart-1` | `#316CA5` | `#116BB5` |
| `chart-2` | `#DE6F00` | `#DE6F00` |
| `chart-3` | `#DB5FA1` | `#D76AA2` |
| `chart-4` | `#258343` | `#3EAB5E` |
| `chart-5` | `#6F7C8C` | `#7A8798` |

## Tema claro

### Contraste WCAG

| Par | Razão | Mínimo | |
|---|---|---|---|
| `brand` × `brand-foreground` | 5.71:1 | 4.5:1 | ok |
| `foreground` × `background` | 18.54:1 | 4.5:1 | ok |
| `foreground` × `card` | 19.45:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.37:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 5.59:1 | 4.5:1 | ok |
| `ia` × `card` | 7.10:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 6.08:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 12.22:1 | 4.5:1 | ok |
| `ring` × `background` | 5.44:1 | 3:1 | ok |
| `stage-novo-contato` × `card` | 4.28:1 | 3:1 | ok |
| `stage-interesse-identificado` × `card` | 3.28:1 | 3:1 | ok |
| `stage-interesse-qualificado` × `card` | 5.99:1 | 3:1 | ok |
| `stage-com-vendedor` × `card` | 3.39:1 | 3:1 | ok |
| `stage-venda-fechada` × `card` | 4.77:1 | 3:1 | ok |
| `chart-1` × `card` | 5.49:1 | 3:1 | ok |
| `chart-2` × `card` | 3.28:1 | 3:1 | ok |
| `chart-3` × `card` | 3.39:1 | 3:1 | ok |
| `chart-4` × `card` | 4.77:1 | 3:1 | ok |
| `chart-5` × `card` | 4.28:1 | 3:1 | ok |

### Separação (ΔE OKLab ×100)

Visão normal (mínimo 15) e pior caso entre protanopia e deuteranopia (mínimo 8).

| Par | Normal | Pior daltônico | |
|---|---|---|---|
| `eixo-de` × `stage-novo-contato` | 22.7 | 19.3 | ok |
| `eixo-de` × `stage-interesse-identificado` | 38.1 | 34.2 | ok |
| `eixo-de` × `stage-interesse-qualificado` | 18.4 | 11.1 | ok |
| `eixo-de` × `stage-com-vendedor` | 24.2 | 16.7 | ok |
| `eixo-de` × `stage-venda-fechada` | 35.9 | 27.4 | ok |
| `eixo-de` × `chart-1` | 18.4 | 11.3 | ok |
| `eixo-de` × `chart-2` | 38.1 | 34.2 | ok |
| `eixo-de` × `chart-3` | 24.2 | 16.7 | ok |
| `eixo-de` × `chart-4` | 35.9 | 27.4 | ok |
| `eixo-ate` × `stage-novo-contato` | 25.5 | 22.8 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.2 | 26.9 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 31.3 | 30.6 | ok |
| `eixo-ate` × `stage-com-vendedor` | 32.1 | 15.5 | ok |
| `eixo-ate` × `stage-venda-fechada` | 30.8 | 29.8 | ok |
| `eixo-ate` × `chart-1` | 29.4 | 28.4 | ok |
| `eixo-ate` × `chart-2` | 34.2 | 26.9 | ok |
| `eixo-ate` × `chart-3` | 32.1 | 15.5 | ok |
| `eixo-ate` × `chart-4` | 30.8 | 29.8 | ok |
| `ia` × `stage-novo-contato` | 23.6 | 19.8 | ok |
| `ia` × `stage-interesse-identificado` | 39.4 | 34.1 | ok |
| `ia` × `stage-interesse-qualificado` | 17.4 | 8.9 | ok |
| `ia` × `stage-com-vendedor` | 26.6 | 17.4 | ok |
| `ia` × `stage-venda-fechada` | 35.7 | 27.0 | ok |
| `ia` × `chart-1` | 18.0 | 10.1 | ok |
| `ia` × `chart-2` | 39.4 | 34.1 | ok |
| `ia` × `chart-3` | 26.6 | 17.4 | ok |
| `ia` × `chart-4` | 35.7 | 27.0 | ok |
| **Vizinhos** | | | |
| `stage-novo-contato` × `stage-interesse-identificado` | 21.1 | 15.0 | ok |
| `stage-interesse-identificado` × `stage-interesse-qualificado` | 32.6 | 23.4 | ok |
| `stage-interesse-qualificado` × `stage-com-vendedor` | 27.6 | 8.1 | ok |
| `stage-com-vendedor` × `stage-venda-fechada` | 31.9 | 14.0 | ok |
| `chart-1` × `chart-2` | 30.8 | 22.1 | ok |
| `chart-2` × `chart-3` | 17.7 | 15.6 | ok |
| `chart-3` × `chart-4` | 31.9 | 14.0 | ok |
| **warning** (só visão normal ≥ 15) | | | |
| `warning` × `ia` | 51.9 | 47.6 | ok |
| `warning` × `stage-novo-contato` | 31.6 | 29.4 | ok |
| `warning` × `stage-interesse-identificado` | 20.8 | 17.6 | ok |
| `warning` × `stage-interesse-qualificado` | 43.1 | 38.9 | ok |
| `warning` × `stage-com-vendedor` | 30.7 | 24.8 | ok |
| `warning` × `stage-venda-fechada` | 33.0 | 26.0 | ok |

## Tema escuro

### Contraste WCAG

| Par | Razão | Mínimo | |
|---|---|---|---|
| `brand` × `brand-foreground` | 10.96:1 | 4.5:1 | ok |
| `foreground` × `background` | 18.54:1 | 4.5:1 | ok |
| `foreground` × `card` | 17.24:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.77:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 6.10:1 | 4.5:1 | ok |
| `ia` × `card` | 6.64:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 5.49:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 10.97:1 | 4.5:1 | ok |
| `ring` × `background` | 10.96:1 | 3:1 | ok |
| `stage-novo-contato` × `card` | 4.98:1 | 3:1 | ok |
| `stage-interesse-identificado` × `card` | 5.51:1 | 3:1 | ok |
| `stage-interesse-qualificado` × `card` | 3.28:1 | 3:1 | ok |
| `stage-com-vendedor` × `card` | 5.60:1 | 3:1 | ok |
| `stage-venda-fechada` × `card` | 6.19:1 | 3:1 | ok |
| `chart-1` × `card` | 3.28:1 | 3:1 | ok |
| `chart-2` × `card` | 5.51:1 | 3:1 | ok |
| `chart-3` × `card` | 5.60:1 | 3:1 | ok |
| `chart-4` × `card` | 6.19:1 | 3:1 | ok |
| `chart-5` × `card` | 4.98:1 | 3:1 | ok |

### Separação (ΔE OKLab ×100)

Visão normal (mínimo 15) e pior caso entre protanopia e deuteranopia (mínimo 8).

| Par | Normal | Pior daltônico | |
|---|---|---|---|
| `eixo-de` × `stage-novo-contato` | 23.8 | 20.4 | ok |
| `eixo-de` × `stage-interesse-identificado` | 38.1 | 34.2 | ok |
| `eixo-de` × `stage-interesse-qualificado` | 17.5 | 8.4 | ok |
| `eixo-de` × `stage-com-vendedor` | 24.5 | 18.0 | ok |
| `eixo-de` × `stage-venda-fechada` | 39.6 | 30.8 | ok |
| `eixo-de` × `chart-1` | 17.5 | 8.4 | ok |
| `eixo-de` × `chart-2` | 38.1 | 34.2 | ok |
| `eixo-de` × `chart-3` | 24.5 | 18.0 | ok |
| `eixo-de` × `chart-4` | 39.6 | 30.8 | ok |
| `eixo-ate` × `stage-novo-contato` | 22.1 | 19.0 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.2 | 26.9 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 29.3 | 29.1 | ok |
| `eixo-ate` × `stage-com-vendedor` | 30.0 | 14.8 | ok |
| `eixo-ate` × `stage-venda-fechada` | 22.2 | 21.4 | ok |
| `eixo-ate` × `chart-1` | 29.3 | 29.1 | ok |
| `eixo-ate` × `chart-2` | 34.2 | 26.9 | ok |
| `eixo-ate` × `chart-3` | 30.0 | 14.8 | ok |
| `eixo-ate` × `chart-4` | 22.2 | 21.4 | ok |
| `ia` × `stage-novo-contato` | 16.3 | 14.0 | ok |
| `ia` × `stage-interesse-identificado` | 28.5 | 28.3 | ok |
| `ia` × `stage-interesse-qualificado` | 22.0 | 15.7 | ok |
| `ia` × `stage-com-vendedor` | 15.0 | 13.3 | ok |
| `ia` × `stage-venda-fechada` | 29.8 | 21.3 | ok |
| `ia` × `chart-1` | 22.0 | 15.7 | ok |
| `ia` × `chart-2` | 28.5 | 28.3 | ok |
| `ia` × `chart-3` | 15.0 | 13.3 | ok |
| `ia` × `chart-4` | 29.8 | 21.3 | ok |
| **Vizinhos** | | | |
| `stage-novo-contato` × `stage-interesse-identificado` | 19.9 | 15.4 | ok |
| `stage-interesse-identificado` × `stage-interesse-qualificado` | 33.5 | 24.5 | ok |
| `stage-interesse-qualificado` × `stage-com-vendedor` | 26.8 | 9.5 | ok |
| `stage-com-vendedor` × `stage-venda-fechada` | 29.6 | 8.1 | ok |
| `chart-1` × `chart-2` | 33.5 | 24.5 | ok |
| `chart-2` × `chart-3` | 16.7 | 15.4 | ok |
| `chart-3` × `chart-4` | 29.6 | 8.1 | ok |
| **warning** (só visão normal ≥ 15) | | | |
| `warning` × `ia` | 35.3 | 34.6 | ok |
| `warning` × `stage-novo-contato` | 32.6 | 31.1 | ok |
| `warning` × `stage-interesse-identificado` | 27.0 | 23.4 | ok |
| `warning` × `stage-interesse-qualificado` | 46.6 | 42.7 | ok |
| `warning` × `stage-com-vendedor` | 33.1 | 27.9 | ok |
| `warning` × `stage-venda-fechada` | 27.0 | 20.0 | ok |

