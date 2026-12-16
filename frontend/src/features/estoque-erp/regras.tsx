"use client"

import { PlugZap } from "lucide-react"
import Link from "next/link"
import { useState } from "react"

import { Button, buttonVariants } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Selo, type TomSelo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import type { Cliente } from "@/features/onboarding/grades"

import { CabecalhoEstoqueErp } from "./cabecalho-estoque-erp"
import { CODIGOS_SITUACAO, ROTULO_SITUACAO, type CodigoSituacao } from "./rotulos"
import {
  useCadastroErp,
  type CampoClassificacao,
  type ResultadoCadastro,
  type ResumoCadastro,
} from "./use-cadastro-erp"

type TextoVisto = NonNullable<ResumoCadastro["vistos"]>["tipos"][number]

const ERRO_SINCRONIZAR = "Não foi possível sincronizar agora."

const TOM_SITUACAO: Record<CodigoSituacao, TomSelo> = {
  celular: "sucesso",
  a_venda: "sucesso",
  fora: "neutro",
  fora_de_venda: "neutro",
  nao_classificado: "aviso",
}

type Escolha = { sim: CodigoSituacao; nao: CodigoSituacao; rotuloSim: string; rotuloNao: string; prefixo: string }

const ESCOLHA: Record<CampoClassificacao, Escolha> = {
  tipo: { sim: "celular", nao: "fora", rotuloSim: "É celular", rotuloNao: "Não é", prefixo: "Tipo" },
  disponibilidade: {
    sim: "a_venda",
    nao: "fora_de_venda",
    rotuloSim: "À venda",
    rotuloNao: "Fora de venda",
    prefixo: "Disponibilidade",
  },
}

function situacaoConhecida(codigo: string): CodigoSituacao {
  return (CODIGOS_SITUACAO as readonly string[]).includes(codigo) ? (codigo as CodigoSituacao) : "nao_classificado"
}

function LinhaVista({
  campo,
  item,
  ocupado,
  aoEscolher,
}: {
  campo: CampoClassificacao
  item: TextoVisto
  ocupado: boolean
  aoEscolher: (campo: CampoClassificacao, texto: string, valor: boolean) => void
}) {
  const escolha = ESCOLHA[campo]
  const situacao = situacaoConhecida(item.situacao)
  const valor = situacao === escolha.sim ? "sim" : situacao === escolha.nao ? "nao" : null
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium break-words text-foreground">{item.texto}</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {item.quantidade} no ERP, {item.parecem_celular} parecem celular
          </p>
        </div>
        <Selo tom={TOM_SITUACAO[situacao]}>{ROTULO_SITUACAO[situacao]}</Selo>
      </div>
      {item.exemplos.length > 0 ? (
        <p className="text-sm break-words text-muted-foreground">{item.exemplos.slice(0, 3).join(", ")}</p>
      ) : null}
      <GrupoOpcoes
        modo="unica"
        rotulo={`${escolha.prefixo} ${item.texto}`}
        valor={valor}
        desabilitado={ocupado}
        opcoes={[
          { valor: "sim", rotulo: escolha.rotuloSim },
          { valor: "nao", rotulo: escolha.rotuloNao },
        ]}
        onChange={(v) => aoEscolher(campo, item.texto, v === "sim")}
      />
    </li>
  )
}

function SecaoVistos({
  titulo,
  campo,
  itens,
  ocupado,
  aoEscolher,
}: {
  titulo: string
  campo: CampoClassificacao
  itens: TextoVisto[]
  ocupado: boolean
  aoEscolher: (campo: CampoClassificacao, texto: string, valor: boolean) => void
}) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="font-heading text-lg font-semibold">{titulo}</h2>
      {itens.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nada visto ainda</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {itens.map((item) => (
            <LinhaVista key={item.texto} campo={campo} item={item} ocupado={ocupado} aoEscolher={aoEscolher} />
          ))}
        </ul>
      )}
    </section>
  )
}

/** Aba "Regras": como a loja classifica o que o ERP manda (celular ou não, à venda ou não) e o que ela descartou. */
export function RegrasEstoqueErp({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const cadastro = useCadastroErp(cliente, lojaId)
  const { resumo, carregando, erro, semConexao } = cadastro
  const [ocupado, setOcupado] = useState(false)
  const [sincronizando, setSincronizando] = useState(false)
  const [resultado, setResultado] = useState<ResultadoCadastro | null>(null)
  const [erroAcao, setErroAcao] = useState<string | null>(null)

  async function classificar(campo: CampoClassificacao, texto: string, valor: boolean) {
    setOcupado(true)
    setErroAcao(null)
    setResultado(null)
    const r = await cadastro.classificar(campo, texto, valor)
    setOcupado(false)
    if (r.ok) setResultado(r.dados)
    else setErroAcao(r.mensagem)
  }

  async function voltar(erpId: number) {
    setOcupado(true)
    setErroAcao(null)
    setResultado(null)
    const r = await cadastro.voltar(erpId)
    setOcupado(false)
    if (!r.ok) setErroAcao(r.mensagem)
  }

  async function sincronizar() {
    setSincronizando(true)
    setErroAcao(null)
    setResultado(null)
    try {
      const { response } = await cliente.POST("/lojas/{loja_id}/config/erp/sincronizar", {
        params: { path: { loja_id: lojaId } },
      })
      if (!response.ok) setErroAcao(ERRO_SINCRONIZAR)
    } catch {
      setErroAcao(ERRO_SINCRONIZAR)
    }
    await cadastro.recarregar()
    setSincronizando(false)
  }

  if (carregando) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <Skeleton className="h-16" />
        <Skeleton className="h-32" />
        <Skeleton className="h-32" />
      </div>
    )
  }

  if (semConexao) {
    return (
      <EmptyState
        icon={PlugZap}
        title="Conecte o ERP em Ajustes"
        action={
          <Link href="/configuracoes?ajuste=erp" className={buttonVariants({ variant: "outline" })}>
            Abrir Ajustes
          </Link>
        }
      />
    )
  }

  if (!resumo) {
    return (
      <p role="alert" className="text-sm text-danger">
        {erro ?? "Não foi possível carregar o cadastro do ERP."}
      </p>
    )
  }

  const vistos = resumo.vistos
  const ignorados = resumo.regras.ignorados

  return (
    <div>
      <CabecalhoEstoqueErp
        abaAtiva="regras"
        pendentes={resumo.pendentes.length}
        ultimaSincronizacao={resumo.ultima_sincronizacao_em}
        sincronizando={sincronizando}
        aoSincronizar={() => void sincronizar()}
      />
      <div className="flex flex-col gap-8">
        {erroAcao ? (
          <p role="alert" className="text-sm text-danger">
            {erroAcao}
          </p>
        ) : null}
        {resultado ? (
          <p role="status" className="rounded-lg border border-border bg-muted px-4 py-3 text-sm text-foreground">
            Entraram {resultado.entraram} e {resultado.pendentes} ficaram pendentes
          </p>
        ) : null}

        {vistos ? (
          <>
            <SecaoVistos
              titulo="Tipos vistos no ERP"
              campo="tipo"
              itens={vistos.tipos}
              ocupado={ocupado}
              aoEscolher={(c, t, v) => void classificar(c, t, v)}
            />
            <SecaoVistos
              titulo="Disponibilidades vistas"
              campo="disponibilidade"
              itens={vistos.disponibilidades}
              ocupado={ocupado}
              aoEscolher={(c, t, v) => void classificar(c, t, v)}
            />
          </>
        ) : (
          <EmptyState title="Sincronize para ver o que o ERP mandou" />
        )}

        <section className="flex flex-col gap-3">
          <h2 className="font-heading text-lg font-semibold">Marcados como não celular</h2>
          {ignorados.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhum item marcado</p>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">Voltam na próxima sincronização</p>
              <ul className="flex flex-col gap-2">
                {ignorados.map((item) => (
                  <li
                    key={item.erp_produto_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card px-4 py-3"
                  >
                    <span className="min-w-0 break-words text-sm text-foreground">{item.descricao}</span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={ocupado}
                      onClick={() => void voltar(item.erp_produto_id)}
                    >
                      Voltar para a fila
                    </Button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
