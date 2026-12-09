"use client"

import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Expansivel } from "@/components/ui/expansivel"
import { Interruptor } from "@/components/ui/interruptor"
import { SequenciaPassos } from "@/components/ui/sequencia-passos"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"

import { CarregandoConfig, CartaoAjustes, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import { FollowupDetalhes, type CampoSimples } from "./followup-detalhes"
import { ProgramaIndicacao } from "./followup-indicacao"
import { RetornoIa } from "./followup-retorno"
import {
  detalhesDe,
  erroDeDetalhes,
  ETAPAS_TEXTO,
  type ChaveEtapa,
  type ChaveTexto,
  type DetalhesFollowup,
  type ErrosFollowup,
} from "./followup"
import { useConfigFollowup, type ConfigFollowup } from "./use-config-followup"

const PASSOS = ETAPAS_TEXTO.map(({ rotulo }) => rotulo.replace(/ \(.*\)$/, ""))

export function FollowupConfig({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const config = useConfigFollowup(cliente, lojaId)
  return (
    <>
      <CartaoFollowup config={config} />
      <RetornoIa config={config} />
      <ProgramaIndicacao cliente={cliente} lojaId={lojaId} />
    </>
  )
}

const TITULO = "Follow-up automático"
const LINHA = "A IA chama de volta quem parou de responder."
const EXPLICACAO =
  "A IA retoma a conversa com o cliente que parou de responder, uma mensagem por vez, só no horário comercial: uma reabordagem leve, depois a pergunta de preocupação e, por fim, o encerramento que deixa a porta aberta. Clientes com o vendedor não recebem follow-up da IA. Nenhuma dessas mensagens fala de valores."

function CartaoFollowup({ config }: { config: ConfigFollowup }) {
  if (config.salvo === null) {
    return (
      <CartaoAjustes titulo={TITULO} descricao={LINHA} ajuda={EXPLICACAO}>
        <CarregandoConfig falha={config.falha} />
      </CartaoAjustes>
    )
  }
  return <CartaoFollowupPronto config={config} />
}

function CartaoFollowupPronto({ config }: { config: ConfigFollowup }) {
  const toast = useToast()
  const { salvo, salvando, salvar } = config
  const ligado = salvo?.ligado === "sim"
  const [detalhes, setDetalhes] = useState<DetalhesFollowup>(() => detalhesDe(salvo!))
  const [erros, setErros] = useState<ErrosFollowup>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [aberto, setAberto] = useState(false)

  function limpar(campo: keyof ErrosFollowup) {
    setErros((atual) => {
      const resto = { ...atual }
      delete resto[campo]
      return resto
    })
  }

  function alterar(campo: CampoSimples, valor: string) {
    setDetalhes((atual) => ({ ...atual, [campo]: valor }))
    limpar(campo)
  }

  function alterarHoras(chave: ChaveEtapa, valor: string) {
    setDetalhes((atual) => ({ ...atual, horas: { ...atual.horas, [chave]: valor } }))
    limpar("horas_por_etapa")
  }

  function alterarTexto(chave: ChaveTexto, valor: string) {
    setDetalhes((atual) => ({ ...atual, textos: { ...atual.textos, [chave]: valor } }))
    limpar(`textos_etapas.${chave}`)
  }

  /** Salva e, se falhar, mostra o erro; campo de dentro dos detalhes abre o bloco. */
  async function salvarCom(parcial: Parameters<typeof salvar>[0], aviso: string) {
    setGerais([])
    const r = await salvar(parcial)
    if (r.ok) {
      setErros({})
      toast.sucesso(aviso)
      return
    }
    if (r.rede) {
      toast.erro(ERRO_REDE)
      return
    }
    setErros(r.erros)
    setGerais(r.gerais)
    if (Object.keys(r.erros).some(erroDeDetalhes)) setAberto(true)
    toast.erro(ERRO_CAMPOS)
  }

  return (
    <CartaoAjustes
      titulo={TITULO}
      descricao={LINHA}
      ajuda={EXPLICACAO}
      acao={
        <Interruptor
          rotulo={TITULO}
          marcado={ligado}
          ocupado={salvando}
          aoMudar={(v) => void salvarCom({ ligado: v ? "sim" : "nao" }, v ? "Follow-up ligado" : "Follow-up desligado")}
        />
      }
    >
      <SequenciaPassos rotulo="Sequência do follow-up" passos={PASSOS} apagada={!ligado} />
      <div className="flex flex-wrap gap-2">
        <Badge variant="outline">Horário comercial</Badge>
        <Badge variant="outline">Sem valores</Badge>
        <Badge variant="outline">Só clientes com a IA</Badge>
      </div>
      <Expansivel titulo="Ajustar detalhes" aberto={aberto} aoMudar={setAberto}>
        <FollowupDetalhes
          detalhes={detalhes}
          erros={erros}
          salvando={salvando}
          aoAlterar={alterar}
          aoAlterarHoras={alterarHoras}
          aoAlterarTexto={alterarTexto}
          aoSalvar={() => void salvarCom(detalhes, "Follow-up: ajustes salvos")}
        />
      </Expansivel>
      {gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}
    </CartaoAjustes>
  )
}
