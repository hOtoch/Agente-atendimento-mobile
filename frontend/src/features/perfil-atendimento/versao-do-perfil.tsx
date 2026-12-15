import { Badge } from "@/components/ui/badge"
import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

import { OPCOES_DIFERENCIAIS, OPCOES_EMOJI, OPCOES_RITMO, OPCOES_TOM, rotuloDe } from "./rotulos"
import type { SituacaoPerfil, VersaoPerfil } from "./tipos"

type Variante = "success" | "warning" | "danger" | "secondary"

export const SELOS: Record<
  SituacaoPerfil,
  { rotulo: string; variante: Variante; explicacao: string }
> = {
  aprovado: {
    rotulo: "Em uso",
    variante: "success",
    explicacao: "Vale na hora: a IA já atende com este perfil.",
  },
  recusado: {
    rotulo: "Recusado pela equipe",
    variante: "danger",
    explicacao:
      "A equipe da Power derrubou esta versão. A IA segue com o perfil anterior ou com o padrão da Power.",
  },
  substituido: {
    rotulo: "Substituído",
    variante: "secondary",
    explicacao: "Uma versão mais nova tomou o lugar desta.",
  },
}

const SELO_DESATIVADO = {
  rotulo: "Desativado",
  variante: "secondary" as Variante,
  explicacao: "Você desativou o perfil: a IA atende no padrão da Power. Ative para voltar a usá-lo.",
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

function data(iso: string): string {
  return new Date(iso).toLocaleDateString("pt-BR")
}

/**
 * Uma versão do perfil, só para leitura: situação, respostas e o texto exato da IA. A aprovada
 * mostra desde quando vale e quem enviou; `desativado` = a loja desligou o perfil.
 */
export function VersaoDoPerfil({
  versao,
  titulo,
  desativado = false,
}: {
  versao: VersaoPerfil
  titulo: string
  desativado?: boolean
}) {
  const { respostas } = versao
  const emUso = versao.situacao === "aprovado" && !desativado
  const selo = desativado && versao.situacao === "aprovado" ? SELO_DESATIVADO : SELOS[versao.situacao]
  const descricao = emUso
    ? `Em uso desde ${data(versao.aprovado_em ?? versao.criado_em)}${
        versao.enviado_por_email ? ` · enviado por ${versao.enviado_por_email}` : ""
      }`
    : `Enviada em ${data(versao.criado_em)}.`
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="flex flex-wrap items-center gap-2">
            {titulo} <span className="text-muted-foreground">· versão {versao.numero}</span>
            <Badge variant={selo.variante}>{selo.rotulo}</Badge>
          </h2>
        </CardTitle>
        <CardDescription>{descricao}</CardDescription>
        <AjudaCampo rotulo={`Situação da versão ${versao.numero}`}>{selo.explicacao}</AjudaCampo>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {versao.situacao === "recusado" && versao.motivo_recusa ? (
          <p role="note" className="rounded-lg bg-muted px-3 py-2 text-sm">
            <span className="font-medium">Motivo:</span> {versao.motivo_recusa}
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
            <Item rotulo="Como a equipe cumprimenta">
              <Lista itens={respostas.cumprimentos ?? []} />
            </Item>
            <Item rotulo="Como a equipe se despede">
              <Lista itens={respostas.despedidas ?? []} />
            </Item>
            <Item rotulo="Frases típicas da equipe">
              <Lista itens={respostas.frases ?? []} />
            </Item>
            <Item rotulo="Adapta-se ao jeito do cliente">
              {respostas.rapport === false ? "Não" : "Sim"}
            </Item>
          </dl>
        </section>

        {versao.texto_prompt ? (
          <BlocoLeitura titulo="Texto que a IA recebe">{versao.texto_prompt}</BlocoLeitura>
        ) : null}
      </CardContent>
    </Card>
  )
}
