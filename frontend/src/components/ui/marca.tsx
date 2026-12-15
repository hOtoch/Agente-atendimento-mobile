import { useId } from "react"

import { cn } from "@/lib/utils"

type TamanhoSimbolo = "xs" | "sm" | "md" | "lg"
// "marca" = gradiente do eixo (roxo -> ciano); "atual" = uma cor só (currentColor).
type TomSimbolo = "marca" | "atual"
// x1, y1, x2, y2 em coordenadas do desenho (gradientUnits="userSpaceOnUse").
type VetorGradiente = [number, number, number, number]

// Símbolo revisado (docs/specs/040-identidade-revisada/vetores/simbolo.svg), no sistema de 647 x 304:
// arco de cima do anel, arco de baixo do anel e a lente do equador (dois arcos longos e quase retos).
const CAMINHO_SIMBOLO =
  "M173.25 129A152 152 0 0 1 473.75 129L441.78 129A120.5 120.5 0 0 0 205.22 129Z M173.25 175A152 152 0 0 0 473.75 175L441.78 175A120.5 120.5 0 0 1 205.22 175Z M0.5 152A3733.04 3733.04 0 0 1 646.5 152A3733.04 3733.04 0 0 1 0.5 152Z"
const VIEWBOX_SIMBOLO = { largura: 647, altura: 304 }
// Gradiente na diagonal do desenho, em coordenadas do próprio desenho (roxo no canto de cima à esquerda).
const VETOR_SIMBOLO: VetorGradiente = [213.8, 100.9, 527.9, 247.9]

// Largura de cada tamanho (a altura sai da proporção 647:304; as alturas visuais seguem as da marca anterior).
const TAMANHO_SIMBOLO: Record<TamanhoSimbolo, string> = {
  xs: "w-6",
  sm: "w-8",
  md: "w-11",
  lg: "w-16",
}

/** Id estável por instância para o gradiente (vários na mesma tela não podem dividir um id). */
function useIdGradiente() {
  return `eixo-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`
}

/** Gradiente do eixo, nos tokens `--eixo-de` e `--eixo-ate` (sem cor fixa). */
function GradienteEixo({ id, vetor }: { id: string; vetor?: VetorGradiente }) {
  const [x1, y1, x2, y2] = vetor ?? []
  return (
    <defs>
      <linearGradient
        id={id}
        {...(vetor ? { gradientUnits: "userSpaceOnUse" as const, x1, y1, x2, y2 } : {})}
      >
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
      viewBox={`0 0 ${VIEWBOX_SIMBOLO.largura} ${VIEWBOX_SIMBOLO.altura}`}
      {...(titulo ? { role: "img" } : { "aria-hidden": true, focusable: false })}
      className={cn(
        "h-auto shrink-0 overflow-visible",
        TAMANHO_SIMBOLO[tamanho],
        className,
      )}
    >
      {titulo ? <title>{titulo}</title> : null}
      {comGradiente ? <GradienteEixo id={id} vetor={VETOR_SIMBOLO} /> : null}
      <path
        d={CAMINHO_SIMBOLO}
        fill={comGradiente ? `url(#${id})` : "currentColor"}
        // ~24 px: sem reforço a lente e o anel viram fios; o contorno extra (~1 px) engrossa os dois.
        {...(mini
          ? {
              stroke: comGradiente ? `url(#${id})` : "currentColor",
              strokeWidth: 24,
              strokeLinejoin: "round" as const,
            }
          : {})}
      />
    </svg>
  )
}

// Logotipo revisado (vetores/logotipo.svg e logotipo-registro.svg), no sistema de 635 x 123 (662 com o ®):
// "Equ" e "tor" na cor do texto, "AI" em gradiente e o ® (vetores/logotipo-registro.svg).
const LETRAS_TEXTO = [
  "M81 94.5V80.78H19.69V54.23H76.38V40.51H19.69V15.22H80.83V1.5H-0V94.5ZM159.61 36.36C151.71 28.81 142.06 25.03 130.52 25.03C118.35 25.03 108.08 28.43 100.01 35.35C91.95 42.27 88 50.58 88 60.52C88 70.46 91.95 78.9 100.01 85.82C108.08 92.74 118.19 96.14 130.37 96.14C142.22 96.14 151.87 92.49 159.61 85.06V122.44H177V26.67H159.61ZM133.05 83.43C124.99 83.43 118.35 81.29 113.29 76.88C108.23 72.48 105.71 66.94 105.71 60.52C105.71 54.1 108.23 48.82 113.29 44.41C118.35 40.01 124.99 37.74 133.05 37.74C141.12 37.74 147.6 40.01 152.66 44.41C157.71 48.82 160.24 54.1 160.24 60.52C160.24 66.94 157.71 72.48 152.66 76.88C147.6 81.29 141.12 83.43 133.05 83.43ZM226.42 96.14C249.89 96.14 264 85.19 264 66.69V26.67H246.4V66.56C246.4 77.01 239.11 83.3 226.42 83.3C213.89 83.3 206.44 76.76 206.44 66.56V26.67H189V66.69C189 84.81 203.59 96.14 226.42 96.14Z",
  "M474.01 79.65C468.66 82.17 463.62 83.43 459.05 83.43C450.39 83.43 445.98 79.15 445.98 70.46V38.5H475.27V26.67H445.98V2.63H428.81V26.67H414V38.5H428.65V70.21C428.65 86.95 438.1 96.14 456.53 96.14C465.82 96.14 473.7 94.25 480 90.47L474.01 79.65ZM483 60.52C483 70.59 487.31 79.02 495.77 85.94C504.39 92.86 515.25 96.26 528.5 96.26C541.75 96.26 552.61 92.86 561.07 85.94C569.69 79.02 574 70.59 574 60.52C574 50.58 569.69 42.27 561.07 35.35C552.61 28.43 541.75 24.91 528.5 24.91C515.25 24.91 504.39 28.43 495.77 35.35C487.31 42.27 483 50.58 483 60.52ZM556.28 60.52C556.28 66.81 553.56 72.23 548.14 76.63C542.87 81.03 536.32 83.3 528.5 83.3C520.68 83.3 514.13 81.03 508.7 76.63C503.44 72.23 500.72 66.81 500.72 60.52C500.72 54.36 503.44 48.94 508.7 44.54C514.13 40.01 520.68 37.74 528.5 37.74C536.32 37.74 542.87 40.01 548.14 44.54C553.56 48.94 556.28 54.36 556.28 60.52ZM601.42 94.5V59.77C601.42 45.55 610.77 38.25 624.07 38.25C627.24 38.25 630.41 38.62 633.42 39.51L635 26.04C631.83 25.28 628.51 24.91 624.86 24.91C613.78 24.91 605.7 28.68 600.63 36.36V26.67H584V94.5Z",
]
const LETRAS_IA =
  "M375 94.5 329.15 1.5H317.33L271 94.5H290.54L301.57 71.6H344.43L355.46 94.5ZM338.92 58.26H307.4L323.16 24.53ZM383 94.5H401V1.5H383Z"
const REGISTRO =
  "M640.67 73.17C638.22 75.62 637 78.58 637 82C637 85.42 638.22 88.38 640.67 90.83C643.12 93.28 646.08 94.5 649.5 94.5C652.92 94.5 655.88 93.28 658.33 90.83C660.83 88.38 662.05 85.42 662.05 82C662.05 78.58 660.83 75.62 658.33 73.17C655.88 70.72 652.92 69.5 649.5 69.5C646.08 69.5 643.12 70.72 640.67 73.17ZM642.61 88.94C640.72 87 639.76 84.7 639.76 82C639.76 79.3 640.72 77 642.61 75.11C644.5 73.17 646.8 72.2 649.5 72.2C652.2 72.2 654.5 73.17 656.39 75.11C658.28 77 659.24 79.3 659.24 82C659.24 84.7 658.28 87 656.39 88.94C654.5 90.83 652.2 91.8 649.5 91.8C646.8 91.8 644.5 90.83 642.61 88.94ZM654.5 79.81C654.5 77.41 652.66 75.72 650.21 75.72H645.06V88.02H647.66V83.89H649.6L651.9 88.02H654.81L652.15 83.48C653.73 82.82 654.5 81.59 654.5 79.81ZM649.6 77.87C651.13 77.87 651.9 78.48 651.9 79.76C651.9 81.13 651.13 81.8 649.6 81.8H647.66V77.87Z"
const VETOR_IA: VetorGradiente = [302.3, 88.3, 402.7, -34.7]
const LARGURA_LOGOTIPO = 635
const LARGURA_LOGOTIPO_REGISTRO = 662
const ALTURA_LOGOTIPO = 123

type MedidasLogotipo = {
  simbolo: string
  letras: string
  gap: string
  descritor: string
  px: { simbolo: number; letras: number; gap: number }
}

/**
 * O símbolo novo é ~2,1× mais largo que alto: fica mais baixo que as letras para o logo caber na barra
 * lateral aberta (15rem − px-4 = 208 px no `md`). As medidas em px espelham as classes (1 unidade = 4 px)
 * e alimentam `larguraLogotipoPx`, conferida no teste.
 */
const TAMANHO_LOGOTIPO: Record<"sm" | "md" | "lg", MedidasLogotipo> = {
  sm: { simbolo: "h-4", letras: "h-6", gap: "gap-1.5", descritor: "text-[0.5rem]", px: { simbolo: 16, letras: 24, gap: 6 } },
  md: { simbolo: "h-5", letras: "h-7", gap: "gap-2", descritor: "text-[0.625rem]", px: { simbolo: 20, letras: 28, gap: 8 } },
  lg: { simbolo: "h-7", letras: "h-10", gap: "gap-2.5", descritor: "text-xs", px: { simbolo: 28, letras: 40, gap: 10 } },
}

/** Largura do logotipo completo (símbolo + espaço + nome) em px, a partir dos viewBox. */
export function larguraLogotipoPx(tamanho: "sm" | "md" | "lg", registro: boolean): number {
  const { px } = TAMANHO_LOGOTIPO[tamanho]
  const nome = registro && tamanho !== "sm" ? LARGURA_LOGOTIPO_REGISTRO : LARGURA_LOGOTIPO
  return (px.simbolo * VIEWBOX_SIMBOLO.largura) / VIEWBOX_SIMBOLO.altura + px.gap + (px.letras * nome) / ALTURA_LOGOTIPO
}

/**
 * Símbolo + "EquAItor" em curvas, com o "AI" em gradiente e o resto na cor do texto.
 * `compacto` = só o símbolo (cabe na barra recolhida). `descritor` = texto pequeno em caixa alta sob o
 * nome (some no compacto). `registro` = ® depois do nome (ignorado no `compacto` e no `sm`). O nome
 * fica num único `role="img"` ("EquAItor"); o resto é decorativo, inclusive o ®.
 */
export function Logotipo({
  compacto = false,
  tamanho = "md",
  descritor,
  registro = false,
  className,
}: {
  compacto?: boolean
  tamanho?: "sm" | "md" | "lg"
  descritor?: string
  registro?: boolean
  className?: string
}) {
  const id = useIdGradiente()
  const { simbolo, letras, gap, descritor: tamanhoDescritor } = TAMANHO_LOGOTIPO[tamanho]
  const comRegistro = registro && tamanho !== "sm"
  const largura = comRegistro ? LARGURA_LOGOTIPO_REGISTRO : LARGURA_LOGOTIPO
  return (
    <span
      data-slot="logotipo"
      role="img"
      aria-label="EquAItor"
      className={cn("inline-flex items-start text-foreground", gap, className)}
    >
      {/* Compacto: o símbolo (2,1 vezes mais largo que alto) cabe na barra recolhida de 3,5 rem. */}
      <SimboloEquador tom="marca" className={compacto ? "w-10" : cn("mt-0.5 w-auto", simbolo)} />
      {compacto ? null : (
        <span className="flex flex-col gap-1">
          <svg
            aria-hidden="true"
            focusable={false}
            xmlns="http://www.w3.org/2000/svg"
            viewBox={`0 0 ${largura} ${ALTURA_LOGOTIPO}`}
            className={cn("w-auto shrink-0 overflow-visible", letras)}
          >
            <GradienteEixo id={id} vetor={VETOR_IA} />
            <g data-slot="letras" fill="currentColor">
              {LETRAS_TEXTO.map((d) => (
                <path key={d} d={d} fill="currentColor" />
              ))}
              {comRegistro ? <path data-slot="registro" d={REGISTRO} fill="currentColor" /> : null}
            </g>
            <path data-slot="ia" d={LETRAS_IA} fill={`url(#${id})`} />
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
 * Arte do eixo (ainda sem uso em tela; aparece na vitrine): o símbolo (647 x 304 reduzido a ~296 de largura: as pontas da lente tocam os trechos do eixo), três órbitas e a linha do eixo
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
      <GradienteEixo id={idSimbolo} vetor={VETOR_SIMBOLO} />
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
        transform="translate(212 160.5) scale(0.4575)"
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
