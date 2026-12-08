"use client"

import { useState } from "react"

import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { Textarea } from "@/components/ui/textarea"
import { mensagemDeErro } from "@/lib/api"

import { errosDoCorpo, type Cliente } from "./grades"
import type { EstadoOnboarding, RespostasNegocio } from "./passos"
import { RodapeAba } from "./rodape-aba"

/** Mesmo limite do backend (`DESAFIO_MAX`). */
const DESAFIO_MAX = 500

const ATENDIMENTOS: OpcaoGrupo[] = [
  { valor: "ate_100", rotulo: "Até 100" },
  { valor: "de_100_a_500", rotulo: "100 a 500" },
  { valor: "de_500_a_2000", rotulo: "500 a 2.000" },
  { valor: "mais_de_2000", rotulo: "Mais de 2.000" },
]
const VENDEDORES: OpcaoGrupo[] = [
  { valor: "um", rotulo: "1" },
  { valor: "de_2_a_5", rotulo: "2 a 5" },
  { valor: "de_6_a_10", rotulo: "6 a 10" },
  { valor: "mais_de_10", rotulo: "Mais de 10" },
]
const CONDICAO: OpcaoGrupo[] = [
  { valor: "novos", rotulo: "Novos" },
  { valor: "seminovos", rotulo: "Seminovos" },
  { valor: "ambos", rotulo: "Novos e seminovos" },
]
const MARCAS: OpcaoGrupo[] = [
  { valor: "apple", rotulo: "Apple" },
  { valor: "samsung", rotulo: "Samsung" },
  { valor: "motorola", rotulo: "Motorola" },
  { valor: "xiaomi", rotulo: "Xiaomi" },
  { valor: "outras", rotulo: "Outras" },
]
const SIM_NAO: OpcaoGrupo[] = [
  { valor: "sim", rotulo: "Sim" },
  { valor: "nao", rotulo: "Não" },
]
const TICKET: OpcaoGrupo[] = [
  { valor: "ate_1500", rotulo: "Até R$ 1.500" },
  { valor: "de_1500_a_3000", rotulo: "R$ 1.500 a 3.000" },
  { valor: "de_3000_a_6000", rotulo: "R$ 3.000 a 6.000" },
  { valor: "mais_de_6000", rotulo: "Mais de R$ 6.000" },
]
const ERP: OpcaoGrupo[] = [
  { valor: "mercado_phone", rotulo: "Mercado Phone" },
  { valor: "outro", rotulo: "Outro", campoTexto: { rotulo: "Qual?", placeholder: "Nome do sistema" } },
  { valor: "nenhum", rotulo: "Nenhum" },
]
const CANAIS: OpcaoGrupo[] = [
  { valor: "whatsapp", rotulo: "WhatsApp" },
  { valor: "instagram", rotulo: "Instagram" },
  { valor: "site", rotulo: "Site" },
  { valor: "loja_fisica", rotulo: "Loja física" },
]
const OBJETIVOS: OpcaoGrupo[] = [
  { valor: "responder_rapido", rotulo: "Responder mais rápido" },
  { valor: "fora_do_horario", rotulo: "Atender fora do horário" },
  { valor: "qualificar", rotulo: "Qualificar antes do vendedor" },
  { valor: "vender_troca", rotulo: "Vender mais na troca" },
]

type Campo =
  | "atendimentos_mes"
  | "vendedores"
  | "condicao"
  | "marcas"
  | "aceita_troca"
  | "ticket_medio"
  | "erp"
  | "canais"
  | "objetivos"
  | "desafio"

type Form = {
  atendimentos_mes: string | null
  vendedores: string | null
  condicao: string | null
  marcas: string[]
  aceita_troca: boolean | null
  ticket_medio: string | null
  erp: string | null
  erp_outro: string
  canais: string[]
  objetivos: string[]
  desafio: string
}

function formDe(n: RespostasNegocio): Form {
  return {
    atendimentos_mes: n.atendimentos_mes ?? null,
    vendedores: n.vendedores ?? null,
    condicao: n.condicao ?? null,
    marcas: n.marcas ?? [],
    aceita_troca: n.aceita_troca ?? null,
    ticket_medio: n.ticket_medio ?? null,
    erp: n.erp ?? null,
    erp_outro: n.erp_outro ?? "",
    canais: n.canais ?? [],
    objetivos: n.objetivos ?? [],
    desafio: n.desafio ?? "",
  }
}

/** O corpo do PUT: o que o dono deixou em branco vai como `null`/lista vazia (salvar parcial vale). */
function corpoDe(f: Form) {
  const outro = f.erp_outro.trim()
  const desafio = f.desafio.trim()
  return {
    atendimentos_mes: f.atendimentos_mes as RespostasNegocio["atendimentos_mes"],
    vendedores: f.vendedores as RespostasNegocio["vendedores"],
    condicao: f.condicao as RespostasNegocio["condicao"],
    marcas: f.marcas as RespostasNegocio["marcas"],
    aceita_troca: f.aceita_troca,
    ticket_medio: f.ticket_medio as RespostasNegocio["ticket_medio"],
    erp: f.erp as RespostasNegocio["erp"],
    erp_outro: f.erp === "outro" && outro ? outro : null,
    canais: f.canais as RespostasNegocio["canais"],
    objetivos: f.objetivos as RespostasNegocio["objetivos"],
    desafio: desafio || null,
  }
}

/** Erro da API por campo: `erp_outro` aparece no cartão do ERP. */
function cartaoDoErro(caminho: string): Campo | null {
  const campo = caminho === "erp_outro" ? "erp" : caminho
  return CAMPOS.includes(campo as Campo) ? (campo as Campo) : null
}

type Pergunta = {
  campo: Campo
  titulo: string
  /** Uma frase curta; a explicação longa vai em `ajuda`. */
  dica?: string
  ajuda?: string
}

/** As 10 perguntas, na ordem em que aparecem, uma por tela. */
const PERGUNTAS: Pergunta[] = [
  { campo: "atendimentos_mes", titulo: "Quantos atendimentos por mês chegam no WhatsApp?" },
  { campo: "vendedores", titulo: "Quantos vendedores atendem clientes?" },
  { campo: "condicao", titulo: "O que a loja vende?" },
  { campo: "marcas", titulo: "Quais marcas?", dica: "Marque todas que a loja vende." },
  { campo: "aceita_troca", titulo: "Aceita aparelho usado na troca?" },
  {
    campo: "ticket_medio",
    titulo: "Qual o ticket médio?",
    ajuda: "É o valor médio de cada venda: divida o faturamento do mês pelo número de vendas.",
  },
  {
    campo: "erp",
    titulo: "Qual sistema (ERP) a loja usa?",
    ajuda: "É o programa em que a loja controla estoque e vendas. Se não usa nenhum, escolha “Nenhum”.",
  },
  { campo: "canais", titulo: "Onde atende clientes hoje?", dica: "Marque todos os canais." },
  { campo: "objetivos", titulo: "O que espera da IA?", dica: "Marque tudo que importa." },
  {
    campo: "desafio",
    titulo: "Qual o maior desafio do atendimento hoje?",
    dica: `Opcional. Até ${DESAFIO_MAX} caracteres.`,
  },
]
const CAMPOS: Campo[] = PERGUNTAS.map((p) => p.campo)
const TOTAL = PERGUNTAS.length

function respondida(campo: Campo, f: Form): boolean {
  switch (campo) {
    case "marcas":
    case "canais":
    case "objetivos":
      return f[campo].length > 0
    case "desafio":
      return f.desafio.trim().length > 0
    default:
      return f[campo] !== null
  }
}

/** Abre na primeira pergunta sem resposta (ou na última, se todas já têm). */
function perguntaInicial(f: Form): number {
  const i = PERGUNTAS.findIndex((p) => !respondida(p.campo, f))
  return i === -1 ? TOTAL - 1 : i
}

const ROTULOS: Partial<Record<Campo, OpcaoGrupo[]>> = {
  atendimentos_mes: ATENDIMENTOS,
  vendedores: VENDEDORES,
  condicao: CONDICAO,
  marcas: MARCAS,
  aceita_troca: SIM_NAO,
  ticket_medio: TICKET,
  erp: ERP,
  canais: CANAIS,
  objetivos: OBJETIVOS,
}

/** A resposta em texto, para o resumo só leitura. */
function textoDaResposta(campo: Campo, f: Form): string {
  if (!respondida(campo, f)) return "Não respondida"
  if (campo === "desafio") return f.desafio.trim()
  const rotulo = (valor: string) => ROTULOS[campo]?.find((o) => o.valor === valor)?.rotulo ?? valor
  if (campo === "marcas" || campo === "canais" || campo === "objetivos") return f[campo].map(rotulo).join(", ")
  if (campo === "aceita_troca") return f.aceita_troca ? "Sim" : "Não"
  const valor = f[campo] as string
  if (campo === "erp" && valor === "outro" && f.erp_outro.trim()) return `Outro: ${f.erp_outro.trim()}`
  return rotulo(valor)
}

/**
 * Aba "Sobre o seu negócio": 10 perguntas de opção pronta (a última, texto opcional), uma por tela.
 * "Próxima" salva o que já foi respondido (`PUT /onboarding/negocio` aceita respostas parciais);
 * na última, "Salvar e continuar" segue para a próxima etapa. Depois de liberada a loja, só um resumo.
 */
export function AbaNegocio({
  cliente,
  lojaId,
  negocio,
  editavel,
  aoSalvar,
  aoContinuar,
  aoVoltar,
}: {
  cliente: Cliente
  lojaId: string
  negocio: RespostasNegocio
  editavel: boolean
  /** Recebe o estado devolvido pela API depois de salvar. */
  aoSalvar: (estado: EstadoOnboarding) => void
  aoContinuar: () => void
  /** Sem ele (primeira aba) o Voltar da primeira pergunta fica desabilitado. */
  aoVoltar?: () => void
}) {
  const [f, setF] = useState<Form>(() => formDe(negocio))
  const [indice, setIndice] = useState(() => perguntaInicial(formDe(negocio)))
  const [erros, setErros] = useState<Partial<Record<Campo, string>>>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [salvando, setSalvando] = useState(false)
  const somenteLeitura = !editavel

  function mudar<K extends keyof Form>(chave: K, valor: Form[K], cartao: Campo) {
    setF((atual) => ({ ...atual, [chave]: valor }))
    setErros((atual) => {
      if (!atual[cartao]) return atual
      const resto = { ...atual }
      delete resto[cartao]
      return resto
    })
  }

  /** Salva tudo o que já foi respondido; `proximo` roda só se a API aceitou. */
  async function salvar(proximo: () => void) {
    setSalvando(true)
    setErros({})
    setGerais([])
    try {
      const { data, error, response } = await cliente.PUT("/lojas/{loja_id}/onboarding/negocio", {
        params: { path: { loja_id: lojaId } },
        body: corpoDe(f),
      })
      if (response.ok && data) {
        aoSalvar(data)
        proximo()
        return
      }
      if (response.status === 409) {
        setGerais(["As respostas desta aba não podem mais ser alteradas."])
        return
      }
      const lista = errosDoCorpo(error)
      if (!lista) {
        setGerais(["Não foi possível salvar. Tente de novo."])
        return
      }
      const porCartao: Partial<Record<Campo, string>> = {}
      const resto: string[] = []
      for (const e of lista) {
        const cartao = cartaoDoErro(e.caminho)
        if (cartao && !porCartao[cartao]) porCartao[cartao] = e.mensagem
        else resto.push(e.mensagem || mensagemDeErro(error))
      }
      setErros(porCartao)
      setGerais(resto)
      // Se o problema está numa pergunta que não é a atual, leva o dono até ela.
      const primeiro = PERGUNTAS.findIndex((p) => porCartao[p.campo])
      if (primeiro !== -1 && !porCartao[PERGUNTAS[indice].campo]) setIndice(primeiro)
    } catch {
      setGerais(["Não foi possível salvar. Verifique a conexão e tente de novo."])
    } finally {
      setSalvando(false)
    }
  }

  function voltar() {
    if (indice === 0) {
      aoVoltar?.()
      return
    }
    setErros({})
    setGerais([])
    setIndice(indice - 1)
  }

  if (somenteLeitura) {
    return (
      <div className="flex flex-col gap-4">
        <p className="rounded-lg bg-muted px-3 py-2 text-sm text-muted-foreground">
          A loja já foi liberada: estas respostas ficam somente leitura. Para mudar algo, fale com a equipe.
        </p>
        <ul aria-label="Respostas sobre o seu negócio" className="flex flex-col gap-3 rounded-xl bg-card p-4 ring-1 ring-foreground/10">
          {PERGUNTAS.map((p) => (
            <li key={p.campo} className="flex flex-col gap-0.5">
              <span className="text-sm text-muted-foreground">{p.titulo}</span>
              <span className="text-base font-medium break-words">{textoDaResposta(p.campo, f)}</span>
            </li>
          ))}
        </ul>
        <RodapeAba aoVoltar={aoVoltar} aoContinuar={aoContinuar} rotuloContinuar="Continuar" />
      </div>
    )
  }

  const pergunta = PERGUNTAS[indice]
  const ultima = indice === TOTAL - 1
  const campo = pergunta.campo
  const erro = erros[campo]
  const comum = { desabilitado: salvando }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm font-medium text-muted-foreground">
        Pergunta {indice + 1} de {TOTAL}
      </p>

      <CartaoPergunta key={campo} titulo={pergunta.titulo} dica={pergunta.dica} ajuda={pergunta.ajuda} erro={erro}>
        {(p) => {
          switch (campo) {
            case "atendimentos_mes":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={ATENDIMENTOS}
                  valor={f.atendimentos_mes}
                  onChange={(v) => mudar("atendimentos_mes", v, campo)}
                />
              )
            case "vendedores":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={VENDEDORES}
                  valor={f.vendedores}
                  onChange={(v) => mudar("vendedores", v, campo)}
                />
              )
            case "condicao":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={CONDICAO}
                  valor={f.condicao}
                  onChange={(v) => mudar("condicao", v, campo)}
                />
              )
            case "marcas":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="varias"
                  opcoes={MARCAS}
                  valor={f.marcas}
                  onChange={(v) => mudar("marcas", v, campo)}
                />
              )
            case "aceita_troca":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={SIM_NAO}
                  valor={f.aceita_troca === null ? null : f.aceita_troca ? "sim" : "nao"}
                  onChange={(v) => mudar("aceita_troca", v === "sim", campo)}
                />
              )
            case "ticket_medio":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={TICKET}
                  valor={f.ticket_medio}
                  onChange={(v) => mudar("ticket_medio", v, campo)}
                />
              )
            case "erp":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="unica"
                  opcoes={ERP}
                  valor={f.erp}
                  onChange={(v) => mudar("erp", v, campo)}
                  textos={{ outro: f.erp_outro }}
                  onTextoChange={(_, texto) => mudar("erp_outro", texto, campo)}
                />
              )
            case "canais":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="varias"
                  opcoes={CANAIS}
                  valor={f.canais}
                  onChange={(v) => mudar("canais", v, campo)}
                />
              )
            case "objetivos":
              return (
                <GrupoOpcoes
                  {...p}
                  {...comum}
                  modo="varias"
                  opcoes={OBJETIVOS}
                  valor={f.objetivos}
                  onChange={(v) => mudar("objetivos", v, campo)}
                />
              )
            case "desafio":
              return (
                <Textarea
                  {...p}
                  value={f.desafio}
                  maxLength={DESAFIO_MAX}
                  disabled={salvando}
                  onChange={(e) => mudar("desafio", e.target.value, campo)}
                />
              )
          }
        }}
      </CartaoPergunta>

      {gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}

      <RodapeAba
        aoVoltar={indice === 0 && !aoVoltar ? undefined : voltar}
        aoContinuar={() => void salvar(ultima ? aoContinuar : () => setIndice(indice + 1))}
        rotuloContinuar={ultima ? "Salvar e continuar" : "Próxima"}
        salvando={salvando}
      />
    </div>
  )
}
