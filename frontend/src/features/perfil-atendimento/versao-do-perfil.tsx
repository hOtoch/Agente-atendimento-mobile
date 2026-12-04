import { Badge } from "@/components/ui/badge"
import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

import {
  OPCOES_DIFERENCIAIS,
  OPCOES_EMOJI,
  OPCOES_RITMO,
  OPCOES_TOM,
  rotuloDe,
} from "./rotulos"
import type { SituacaoPerfil, VersaoPerfil } from "./tipos"

type Variante = "success" | "warning" | "danger" | "secondary"

export const SELOS: Record<SituacaoPerfil, { rotulo: string; variante: Variante; explicacao: string }> = {
  em_teste: {
    rotulo: "Em teste",
    variante: "secondary",
    explicacao: "Estamos testando este perfil. Em alguns minutos ele é aprovado ou recusado.",
  },
  em_leitura: {
    rotulo: "Em leitura",
    variante: "secondary",
    explicacao: "Estamos lendo as conversas. Em alguns minutos o perfil vai para a revisão da equipe.",
  },
  falha_leitura: {
    rotulo: "Falha na leitura",
    variante: "danger",
    explicacao:
      "Não conseguimos ler as conversas desta vez. Os arquivos foram apagados: refaça o envio para tentar de novo.",
  },
  em_revisao: {
    rotulo: "Em revisão pela equipe",
    variante: "warning",
    explicacao:
      "A equipe da Power está testando este perfil. Enquanto isso, a IA segue com o perfil aprovado anterior ou, se não houver, com o padrão da Power.",
  },
  aprovado: {
    rotulo: "Aprovado",
    variante: "success",
    explicacao: "Aprovado pela equipe da Power.",
  },
  recusado: {
    rotulo: "Recusado",
    variante: "danger",
    explicacao: "A equipe não aprovou esta versão. A IA segue com o perfil anterior ou com o padrão da Power.",
  },
  substituido: {
    rotulo: "Substituído",
    variante: "secondary",
    explicacao: "Uma versão mais nova tomou o lugar desta.",
  },
}

function SeloSituacao({ situacao }: { situacao: SituacaoPerfil }) {
  const selo = SELOS[situacao]
  return <Badge variant={selo.variante}>{selo.rotulo}</Badge>
}

function Item({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-sm text-muted-foreground">{rotulo}</dt>
      <dd className="text-sm">{children}</dd>
    </div>
  )
}

function Lista({ itens }: { itens: string[] }) {
  if (itens.length === 0) return <span className="text-muted-foreground">Nenhum</span>
  return (
    <ul className="flex flex-col gap-0.5">
      {itens.map((i) => (
        <li key={i}>{i}</li>
      ))}
    </ul>
  )
}

/** Uma versão do perfil, só para leitura: situação, respostas, voz extraída e o texto exato da IA. */
export function VersaoDoPerfil({ versao, titulo }: { versao: VersaoPerfil; titulo: string }) {
  const { respostas, voz } = versao
  const criada = new Date(versao.criado_em).toLocaleDateString("pt-BR")
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="flex flex-wrap items-center gap-2">
            {titulo} <span className="text-muted-foreground">· versão {versao.numero}</span>
            <SeloSituacao situacao={versao.situacao} />
          </h2>
        </CardTitle>
        <CardDescription>
          Enviada em {criada}. {SELOS[versao.situacao].explicacao}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {versao.situacao === "recusado" && versao.motivo_recusa ? (
          <p role="note" className="rounded-lg bg-muted px-3 py-2 text-sm">
            <span className="font-medium">Motivo da recusa:</span> {versao.motivo_recusa}
          </p>
        ) : null}

        <section className="flex flex-col gap-2">
          <h3 className="font-heading text-sm font-semibold">Suas respostas</h3>
          <dl className="grid gap-3 sm:grid-cols-2">
            <Item rotulo="Como a loja fala">{rotuloDe(OPCOES_TOM, respostas.tom)}</Item>
            <Item rotulo="Emojis">{rotuloDe(OPCOES_EMOJI, respostas.emoji)}</Item>
            <Item rotulo="Até chegar na oferta">{rotuloDe(OPCOES_RITMO, respostas.ritmo)}</Item>
            <Item rotulo="Diferenciais">
              <Lista
                itens={[
                  ...(respostas.diferenciais ?? []).map((d) => rotuloDe(OPCOES_DIFERENCIAIS, d)),
                  ...(respostas.diferenciais_extras ?? []),
                ]}
              />
            </Item>
            <Item rotulo="Expressões da equipe">
              <Lista itens={respostas.expressoes ?? []} />
            </Item>
          </dl>
        </section>

        {voz ? (
          <section className="flex flex-col gap-2">
            <h3 className="font-heading text-sm font-semibold">O que lemos das suas conversas</h3>
            <dl className="grid gap-3 sm:grid-cols-2">
              <Item rotulo="Cumprimento típico">{voz.cumprimento ?? <Vazio />}</Item>
              <Item rotulo="Despedida típica">{voz.despedida ?? <Vazio />}</Item>
              <Item rotulo="Expressões da casa">
                <Lista itens={voz.expressoes} />
              </Item>
              <Item rotulo="Frases de exemplo">
                <Lista itens={voz.frases_exemplo} />
              </Item>
            </dl>
          </section>
        ) : null}

        {versao.texto_prompt ? (
          <BlocoLeitura titulo="Texto que a IA recebe">{versao.texto_prompt}</BlocoLeitura>
        ) : null}
      </CardContent>
    </Card>
  )
}

function Vazio() {
  return <span className="text-muted-foreground">Não identificado</span>
}
