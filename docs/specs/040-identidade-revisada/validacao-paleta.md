# Validação da paleta — spec 040 (identidade revisada pelo designer)

Tarefa EQ-277. Mesmo método e mesmos critérios da spec 018 (`docs/specs/018-identidade-equatorial-axis/validacao-paleta.md`): oklch convertido para sRGB, contraste WCAG e ΔE em OKLab (×100), em visão normal e sob simulação de protanopia e deuteranopia (Machado, Oliveira e Fernandes 2009, severidade 1; o pior dos dois entra na coluna "pior daltônico"). O cálculo está em `frontend/src/styles/tokens.test.ts` (roda no CI) e as tabelas abaixo foram geradas a partir dos valores de `frontend/src/styles/tokens.css`.

## O que mudou na paleta

- **Preto `#0C0C0C`** no lugar do Deep Space azulado `#080D17`: fundo do escuro, texto do claro e barra lateral. As superfícies do escuro (`background`, `card`, `popover`, `muted`, `secondary`, `accent`, `border`, `input` e as da barra) são neutras (croma OKLab 0, exigido < 0,01 pelo teste). O matiz azul sai.
- **Claro `#EBEEF2`** no lugar do Ice `#F6FAFC`: fundo do claro e texto do escuro. `muted`, `secondary`, `accent` e `border` do claro são derivados dele (matiz 256 a 258, croma ≤ 0,009, exigido < 0,015 pelo teste), um degrau mais escuro que o fundo; o `card` continua branco.
- **Axis Cyan `#00DAFF`** no lugar do `#00D4FF`: `eixo-ate`, `brand` do escuro, `ring` do escuro e a ação da barra lateral. O ciano fica um pouco fora do gamut sRGB em oklch de 3 casas, então o hex calculado de volta aparece como `#03DAFF`; o teste exige ΔE < 1 contra `#00DAFF`.
- **Purple `#7C3AED`** igual. O Graphite sai: `muted-foreground` virou cinza neutro (claro `#5B6068`, escuro `#A0A0A0`, neutro).
- `ia`, `ia-muted`, `ia-foreground`, `success`, `warning`, `danger`, `stage-*` e `chart-*` **não mudaram**.

## Critérios

- Contraste ≥ 4,5:1: `brand` × `brand-foreground`, `foreground` × `background`/`card`, `muted-foreground` × `card`/`muted`, `ia` × `card`/`ia-muted` (e os textos sobre `primary` e `ia-muted`).
- Contraste ≥ 3:1: `ring` × `background`; cada `stage-*` e `chart-*` × `card`.
- ΔE ≥ 15 (visão normal) e ≥ 8 (pior daltônico) entre cada um de `eixo-de`, `eixo-ate`, `ia` e cada `stage-*` e `chart-1..4`; e entre pares vizinhos de `stage-*` e de `chart-*`.
- `warning` × `ia` e `warning` × `stage-*`: ΔE ≥ 15 em visão normal.

## Critérios relaxados

Nenhum: todos os pares passam nos dois temas, sem precisar ajustar nenhuma etapa ou série. O risco levantado na tech-spec (`ia` × `stage-com-vendedor` no escuro e `ia` × `stage-interesse-qualificado` no claro) não se confirmou: as etapas e a `ia` ficaram iguais e os pares continuam com a mesma folga da spec 018, porque a ΔE compara as cores vivas entre si e elas não mudaram; só os contrastes sobre as superfícies foram recalculados. Os pares com menos folga:

- escuro: `ia` × `stage-com-vendedor` (e `chart-3`) com ΔE 15,0 (mínimo 15); `stage-com-vendedor` × `stage-venda-fechada` (e `chart-3` × `chart-4`) com 8,1 sob daltonismo (mínimo 8); `eixo-de` × `stage-interesse-qualificado` com 8,4 sob daltonismo.
- claro: `stage-interesse-qualificado` × `stage-com-vendedor` com 8,1 sob daltonismo; `ia` × `stage-interesse-qualificado` com 8,9.

Qualquer ajuste futuro nesses tokens deve rodar `tokens.test.ts`.

## Contrastes que dependem das superfícies novas

Os pares que envolvem `background`, `card`, `muted` e `brand`/`brand-foreground` são os que a paleta nova mexeu; estão nas tabelas abaixo, todos "ok". Destaques: botão principal do claro (roxo × branco) 5,71:1 e do escuro (ciano × preto) acima de 10:1; `foreground` × `background` acima de 15:1 nos dois temas.

## Valores finais das cores vivas (hex aproximado do oklch de `tokens.css`)

| Token | Claro | Escuro |
|---|---|---|
| `eixo-de` | `#7C3AED` | `#7C3AED` |
| `eixo-ate` | `#03DAFF` | `#03DAFF` |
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

## Valores finais das superfícies e do texto (hex aproximado)

| Token | Claro | Escuro |
|---|---|---|
| `background` | `#EBEEF2` | `#0C0C0C` |
| `foreground` | `#0C0C0C` | `#EBEEF2` |
| `card` | `#FFFFFF` | `#161616` |
| `muted` | `#E3E6EB` | `#1E1E1E` |
| `secondary` | `#E2E5E9` | `#222222` |
| `accent` | `#DCE0E6` | `#292929` |
| `border` | `#D9DDE3` | `#2C2C2C` |
| `input` | `#D9DDE3` | `#333333` |
| `muted-foreground` | `#5B6068` | `#A0A0A0` |
| `brand` | `#7C3AED` | `#03DAFF` |
| `brand-foreground` | `#FFFFFF` | `#0C0C0C` |
| `sidebar` | `#0C0C0C` | `#0C0C0C` |
| `sidebar-border` | `#2C2C2C` | `#2C2C2C` |

A barra lateral vive sempre no escuro: os valores de `:root` e de `.dark` são iguais (`sidebar` `#0C0C0C`, `sidebar-border` `#2C2C2C`).

## Tema claro

### Contraste WCAG

| Par | Razão | Mínimo | |
|---|---|---|---|
| `brand` × `brand-foreground` | 5.71:1 | 4.5:1 | ok |
| `foreground` × `background` | 16.82:1 | 4.5:1 | ok |
| `foreground` × `card` | 19.57:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.34:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 5.08:1 | 4.5:1 | ok |
| `ia` × `card` | 7.10:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 6.08:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 12.22:1 | 4.5:1 | ok |
| `ring` × `background` | 4.91:1 | 3:1 | ok |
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
| `eixo-ate` × `stage-novo-contato` | 26.8 | 23.9 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.6 | 27.0 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 32.8 | 32.2 | ok |
| `eixo-ate` × `stage-com-vendedor` | 33.0 | 16.3 | ok |
| `eixo-ate` × `stage-venda-fechada` | 31.6 | 30.7 | ok |
| `eixo-ate` × `chart-1` | 30.9 | 29.9 | ok |
| `eixo-ate` × `chart-2` | 34.6 | 27.0 | ok |
| `eixo-ate` × `chart-3` | 33.0 | 16.3 | ok |
| `eixo-ate` × `chart-4` | 31.6 | 30.7 | ok |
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
| `brand` × `brand-foreground` | 11.61:1 | 4.5:1 | ok |
| `foreground` × `background` | 16.82:1 | 4.5:1 | ok |
| `foreground` × `card` | 15.56:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.90:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 6.36:1 | 4.5:1 | ok |
| `ia` × `card` | 6.65:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 5.49:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 10.97:1 | 4.5:1 | ok |
| `ring` × `background` | 11.61:1 | 3:1 | ok |
| `stage-novo-contato` × `card` | 4.98:1 | 3:1 | ok |
| `stage-interesse-identificado` × `card` | 5.52:1 | 3:1 | ok |
| `stage-interesse-qualificado` × `card` | 3.29:1 | 3:1 | ok |
| `stage-com-vendedor` × `card` | 5.61:1 | 3:1 | ok |
| `stage-venda-fechada` × `card` | 6.20:1 | 3:1 | ok |
| `chart-1` × `card` | 3.29:1 | 3:1 | ok |
| `chart-2` × `card` | 5.52:1 | 3:1 | ok |
| `chart-3` × `card` | 5.61:1 | 3:1 | ok |
| `chart-4` × `card` | 6.20:1 | 3:1 | ok |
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
| `eixo-ate` × `stage-novo-contato` | 23.3 | 20.1 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.6 | 27.0 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 30.9 | 30.7 | ok |
| `eixo-ate` × `stage-com-vendedor` | 30.9 | 15.6 | ok |
| `eixo-ate` × `stage-venda-fechada` | 22.5 | 21.8 | ok |
| `eixo-ate` × `chart-1` | 30.9 | 30.7 | ok |
| `eixo-ate` × `chart-2` | 34.6 | 27.0 | ok |
| `eixo-ate` × `chart-3` | 30.9 | 15.6 | ok |
| `eixo-ate` × `chart-4` | 22.5 | 21.8 | ok |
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
