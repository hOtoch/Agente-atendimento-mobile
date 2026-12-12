import { useId } from "react"

import { cn } from "@/lib/utils"

type TamanhoSimbolo = "xs" | "sm" | "md" | "lg"
// "marca" = gradiente do eixo (roxo -> ciano); "atual" = uma cor só (currentColor).
type TomSimbolo = "marca" | "atual"

// Contornos oficiais (vetores/logo_horizontal_light.svg), no sistema de 114 de largura:
// arco de cima do anel, arco de baixo do anel e a lente do equador.
const CAMINHO_SIMBOLO =
  "M25 44 A32 32 0 0 1 89 44 L81 43 A24 24 0 0 0 33 43 Z M25 56 A32 32 0 0 0 89 56 L81 57 A24 24 0 0 1 33 57 Z M0 50 Q57 39 114 50 Q57 61 0 50Z"

// Recorte comum do símbolo e das letras (mesma altura útil e mesmo centro vertical).
const RECORTE_Y = "9 82"

const TAMANHO_SIMBOLO: Record<TamanhoSimbolo, string> = {
  xs: "w-4",
  sm: "w-5",
  md: "w-7",
  lg: "w-10",
}

/** Id estável por instância para o gradiente (vários na mesma tela não podem dividir um id). */
function useIdGradiente() {
  return `eixo-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`
}

/** Gradiente do eixo, nos tokens `--eixo-de` e `--eixo-ate` (sem cor fixa). */
function GradienteEixo({ id }: { id: string }) {
  return (
    <defs>
      <linearGradient id={id}>
        <stop offset="0" style={{ stopColor: "var(--eixo-de)" }} />
        <stop offset="1" style={{ stopColor: "var(--eixo-ate)" }} />
      </linearGradient>
    </defs>
  )
}

/**
 * Anel cortado por uma lente horizontal. Decorativo por padrão (`aria-hidden`); com `titulo`,
 * vira `role="img"` com `<title>`. Tom `marca`: gradiente do eixo; `atual`: `currentColor`.
 */
export function SimboloEquador({
  tamanho = "md",
  tom = "marca",
  titulo,
  className,
}: {
  tamanho?: TamanhoSimbolo
  tom?: TomSimbolo
  titulo?: string
  className?: string
}) {
  const id = useIdGradiente()
  const comGradiente = tom !== "atual"
  const mini = tamanho === "xs"
  return (
    <svg
      data-slot="simbolo-equador"
      xmlns="http://www.w3.org/2000/svg"
      viewBox={`0 ${RECORTE_Y.split(" ")[0]} 114 ${RECORTE_Y.split(" ")[1]}`}
      {...(titulo ? { role: "img" } : { "aria-hidden": true, focusable: false })}
      className={cn(
        "h-auto shrink-0 overflow-visible",
        TAMANHO_SIMBOLO[tamanho],
        className,
      )}
    >
      {titulo ? <title>{titulo}</title> : null}
      {comGradiente ? <GradienteEixo id={id} /> : null}
      <path
        d={CAMINHO_SIMBOLO}
        fill={comGradiente ? `url(#${id})` : "currentColor"}
        // 16 px: sem reforço a lente e o anel viram fios; o contorno extra engrossa os dois.
        {...(mini
          ? {
              stroke: comGradiente ? `url(#${id})` : "currentColor",
              strokeWidth: 5,
              strokeLinejoin: "round" as const,
            }
          : {})}
      />
    </svg>
  )
}

// Letras em curvas (vetores/logo_horizontal_light.svg: E, q, u, A, I, t, o, r), cada uma com
// o seu transform (escala com Y invertido). "A" e "I" levam o gradiente.
const LETRAS: { d: string; x: string; ia?: boolean }[] = [
  {
    d: "M136 0H1138V195H358V663H1080V856H358V1295H1138V1490H136Z",
    x: "0.000",
  },
  {
    d: "M1061 -418V1056H854V904H851C784 1020 661 1077 524 1077C251 1077 67 854 67 528C67 201 250 -21 525 -21C663 -21 776 38 847 159H850V-418ZM568 161C398 161 281 290 281 528C281 767 398 896 568 896C748 896 864 750 864 528C864 306 748 161 568 161Z",
    x: "48.670",
  },
  {
    d: "M501 -21C641 -21 748 39 820 159V0H1027V1056H816V448C816 252 705 168 562 168C415 168 330 255 330 424V1056H119V398C119 122 284 -21 501 -21Z",
    x: "96.259",
  },
  {
    d: "M16 0H252L388 387H989L1121 0H1362L825 1490H557ZM455 576 548 840C589 963 632 1094 692 1287C751 1094 793 963 834 840L924 576Z",
    ia: true,
    x: "142.435",
  },
  {
    d: "M358 1490H136V0H358Z",
    ia: true,
    x: "198.295",
  },
  {
    d: "M628 1056H414V1344H202V1056H16V882H202V252C202 82 297 0 495 0H628V174H525C441 174 414 201 414 279V882H628Z",
    x: "217.372",
  },
  {
    d: "M573 -24C875 -24 1078 201 1078 526C1078 853 875 1080 573 1080C271 1080 67 853 67 526C67 201 271 -24 573 -24ZM573 158C392 158 281 301 281 526C281 753 393 898 573 898C753 898 865 753 865 526C865 302 754 158 573 158Z",
    x: "244.013",
  },
  {
    d: "M119 0H330V624C330 796 427 877 546 877C595 877 641 870 657 867V1064C640 1066 612 1069 580 1069C446 1069 364 1000 325 885H321V1056H119Z",
    x: "290.189",
  },
]

const TAMANHO_LOGOTIPO: Record<"sm" | "md" | "lg", { altura: string; gap: string; descritor: string }> = {
  sm: { altura: "h-6", gap: "gap-1.5", descritor: "text-[0.5rem]" },
  md: { altura: "h-8", gap: "gap-2", descritor: "text-[0.625rem]" },
  lg: { altura: "h-11", gap: "gap-2.5", descritor: "text-xs" },
}

/**
 * Símbolo + "EquAItor" em curvas, com o "AI" em gradiente e o resto na cor do texto.
 * `compacto` = só o símbolo. `descritor` = texto pequeno em caixa alta sob o nome (some no
 * compacto). O nome fica num único `role="img"` ("EquAItor"); o resto é decorativo.
 */
export function Logotipo({
  compacto = false,
  tamanho = "md",
  descritor,
  className,
}: {
  compacto?: boolean
  tamanho?: "sm" | "md" | "lg"
  descritor?: string
  className?: string
}) {
  const id = useIdGradiente()
  const { altura, gap, descritor: tamanhoDescritor } = TAMANHO_LOGOTIPO[tamanho]
  const [recorteY, recorteAltura] = RECORTE_Y.split(" ")
  return (
    <span
      data-slot="logotipo"
      role="img"
      aria-label="EquAItor"
      className={cn("inline-flex items-start text-foreground", gap, className)}
    >
      <SimboloEquador tom="marca" className={cn("w-auto", altura)} />
      {compacto ? null : (
        <span className="flex flex-col gap-1">
          <svg
            aria-hidden="true"
            focusable={false}
            xmlns="http://www.w3.org/2000/svg"
            viewBox={`0 ${recorteY} 335 ${recorteAltura}`}
            className={cn("w-auto shrink-0 overflow-visible", altura)}
          >
            <GradienteEixo id={id} />
            <g data-slot="letras">
              {LETRAS.map((letra) => (
                <path
                  key={letra.x}
                  d={letra.d}
                  transform={`translate(${letra.x} 76) scale(0.041563 -0.037109)`}
                  fill={letra.ia ? `url(#${id})` : "currentColor"}
                  {...(letra.ia ? { "data-slot": "ia" } : {})}
                />
              ))}
            </g>
          </svg>
          {descritor ? (
            <span
              aria-hidden="true"
              className={cn(
                "font-medium uppercase leading-none tracking-[0.2em] text-muted-foreground",
                tamanhoDescritor,
              )}
            >
              {descritor}
            </span>
          ) : null}
        </span>
      )}
    </span>
  )
}

/** Fio em gradiente (decorativo). Estica na largura do contêiner. */
export function LinhaEixo({ className }: { className?: string }) {
  const id = useIdGradiente()
  return (
    <svg
      data-slot="linha-eixo"
      aria-hidden="true"
      focusable={false}
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 800 40"
      preserveAspectRatio="none"
      className={cn("h-2 w-full", className)}
    >
      <GradienteEixo id={id} />
      <rect x="0" y="18" width="800" height="4" rx="2" fill={`url(#${id})`} />
    </svg>
  )
}

/** Arco de horizonte em gradiente (decorativo). `traco` = espessura na escala do desenho (800 de largura). */
export function Horizonte({ className, traco = 5 }: { className?: string; traco?: number }) {
  const id = useIdGradiente()
  return (
    <svg
      data-slot="horizonte"
      aria-hidden="true"
      focusable={false}
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 800 400"
      className={cn("h-auto w-full", className)}
    >
      <GradienteEixo id={id} />
      <path d="M-20 390 Q400 -180 820 390" fill="none" stroke={`url(#${id})`} strokeWidth={traco} />
    </svg>
  )
}

// Órbitas (raio) e pontos (cx, cy, r) da arte, no centro (360, 230) do viewBox 720 x 460.
const ORBITAS_ARTE = [128, 176, 224]
const PONTOS_ARTE: [number, number, number][] = [
  [504, 129, 3.5],
  [150, 307, 3.5],
  [296, 119, 2.5],
]

/**
 * Arte do eixo (ainda sem uso em tela; aparece na vitrine): o símbolo ampliado, três órbitas e a linha do eixo
 * cruzando o painel, que some nas bordas. Decorativa (`aria-hidden`). Só tokens: contorno em
 * `--border`, pontos em `--muted-foreground`, gradiente em `--eixo-de` / `--eixo-ate`.
 */
export function ArteEixo({ className }: { className?: string }) {
  const base = useIdGradiente()
  const idSimbolo = `${base}-simbolo`
  const idEsquerda = `${base}-esq`
  const idDireita = `${base}-dir`
  return (
    <svg
      data-slot="arte-eixo"
      aria-hidden="true"
      focusable={false}
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 720 460"
      className={cn("h-auto w-full", className)}
    >
      <GradienteEixo id={idSimbolo} />
      <defs>
        {/* Pontas que esmaecem: a mesma cor do eixo, com opacidade 0 na borda do painel. */}
        <linearGradient id={idEsquerda}>
          <stop offset="0" style={{ stopColor: "var(--eixo-de)", stopOpacity: 0 }} />
          <stop offset="1" style={{ stopColor: "var(--eixo-de)" }} />
        </linearGradient>
        <linearGradient id={idDireita}>
          <stop offset="0" style={{ stopColor: "var(--eixo-ate)" }} />
          <stop offset="1" style={{ stopColor: "var(--eixo-ate)", stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      {ORBITAS_ARTE.map((raio) => (
        <circle
          key={raio}
          cx={360}
          cy={230}
          r={raio}
          fill="none"
          vectorEffect="non-scaling-stroke"
          style={{ stroke: "var(--border)", strokeWidth: 1 }}
        />
      ))}
      {PONTOS_ARTE.map(([cx, cy, r]) => (
        <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} style={{ fill: "var(--muted-foreground)" }} />
      ))}
      <rect data-slot="trecho-eixo" x={0} y={229} width={212} height={2} fill={`url(#${idEsquerda})`} />
      <rect data-slot="trecho-eixo" x={508} y={229} width={212} height={2} fill={`url(#${idDireita})`} />
      <path
        data-slot="simbolo"
        d={CAMINHO_SIMBOLO}
        transform="translate(211.8 100) scale(2.6)"
        fill={`url(#${idSimbolo})`}
      />
    </svg>
  )
}

/** Selo "feito com EquAItor" (hoje só aparece na vitrine do design system). */
export function SeloEquaitor({ className }: { className?: string }) {
  return (
    <span
      data-slot="selo-equaitor"
      className={cn("inline-flex items-center gap-1.5 text-xs text-muted-foreground", className)}
    >
      <span>feito com</span>
      <Logotipo tamanho="sm" className="gap-1" />
    </span>
  )
}
