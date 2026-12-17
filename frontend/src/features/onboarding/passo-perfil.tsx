"use client"

import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { useToast } from "@/components/ui/toast"
import {
  CamposHorarioLoja,
  limparErroDia,
  mudarDiaForm,
} from "@/features/configuracoes/horario-loja-painel"
import { semErros, temErros, validarForm, type ErrosHorarioLoja, type FormHorarioLoja } from "@/features/configuracoes/horario-loja"
import { useConfigHorarioLoja } from "@/features/configuracoes/use-config-horario-loja"

import {
  garantiasIniciais,
  notaFiscalParaOpcao,
  opcaoParaNotaFiscal,
  type OpcaoNotaFiscal,
} from "./conversores"
import { errosPorCampo } from "./formulario"
import type { Cliente } from "./grades"
import { useRegistrarSalvar, type RegistrarSalvar } from "./salvar-aba"

type Perfil = {
  nome_exibicao: string
  // Não é perguntado aqui (o tom é do Atendimento), mas volta intacto no PUT: salvar não apaga o tom antigo.
  tom_de_voz: string
  endereco: string
  whatsapp_contato: string
  responder_em_audio: boolean
  // Texto único antigo: continua guardado (vale para quem ainda não preencheu os dois novos).
  garantia?: string | null
  garantia_novo?: string | null
  garantia_seminovo?: string | null
  nota_fiscal?: boolean | null
  nota_fiscal_observacao?: string | null
  outras_informacoes?: string | null
  entrega_motoboy: boolean
  entrega_observacao?: string | null
  nome_atendente?: string | null
  papel_atendente?: string | null
  // Campos do M13 de outras telas: vêm da API e voltam intactos no PUT.
  comandos_cliente_ativos: boolean
  programa_indicacao?: string | null
}

const VAZIO: Perfil = {
  nome_exibicao: "",
  tom_de_voz: "",
  endereco: "",
  whatsapp_contato: "",
  responder_em_audio: true,
  entrega_motoboy: false,
  comandos_cliente_ativos: true,
}

/** Mesmo limite do backend (`outras_informacoes`). */
const OUTRAS_INFORMACOES_MAX = 1000

const CAMPOS_TEXTO_OPCIONAIS = [
  "garantia",
  "garantia_novo",
  "garantia_seminovo",
  "nota_fiscal_observacao",
  "outras_informacoes",
  "entrega_observacao",
  "nome_atendente",
  "papel_atendente",
] as const

/** Texto em branco volta para a API como `null` (a loja não preencheu). */
function textosOpcionais(perfil: Perfil): Partial<Perfil> {
  const saida: Partial<Perfil> = {}
  for (const campo of CAMPOS_TEXTO_OPCIONAIS) saida[campo] = perfil[campo]?.trim() || null
  return saida
}

/** O perfil que volta da API traz `horarios` (texto antigo); aqui ele não é editado nem reenviado. */
function semHorarios<T extends { horarios?: unknown }>(dados: T): Omit<T, "horarios"> {
  const copia = { ...dados }
  delete copia.horarios
  return copia
}

const OPCOES_SIM_NAO: OpcaoGrupo[] = [
  { valor: "sim", rotulo: "Sim" },
  { valor: "nao", rotulo: "Não" },
]

const OPCOES_NOTA_FISCAL: OpcaoGrupo[] = [
  { valor: "sim", rotulo: "Sim" },
  { valor: "nao", rotulo: "Não" },
  { valor: "nao_informado", rotulo: "Não informado" },
]

export function PassoPerfil({
  cliente,
  lojaId,
  aoSalvar,
  registrarSalvar,
}: {
  cliente: Cliente
  lojaId: string
  aoSalvar: () => void
  /** No onboarding em abas o rodapé salva (some o botão Salvar do passo). */
  registrarSalvar?: RegistrarSalvar
}) {
  const toast = useToast()
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const horario = useConfigHorarioLoja(cliente, lojaId)
  // A grade editada; nasce do que a loja já salvou assim que a leitura chega.
  const [formHorario, setFormHorario] = useState<FormHorarioLoja | null>(null)
  const [errosHorario, setErrosHorario] = useState<ErrosHorarioLoja>(semErros())
  if (formHorario === null && horario.salvo !== null) setFormHorario(horario.salvo)
  const [erros, setErros] = useState<Record<string, string>>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/config/perfil", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok) {
          setFalha("Não foi possível carregar os dados da loja.")
          return
        }
        setPerfil(
          data ? { ...VAZIO, ...semHorarios(data), nota_fiscal: data.nota_fiscal ?? null, ...garantiasIniciais(data) } : VAZIO,
        )
      })
      .catch(() => ativo && setFalha("Não foi possível carregar os dados da loja."))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  function alterar<K extends keyof Perfil>(campo: K, valor: Perfil[K]) {
    setPerfil((atual) => (atual ? { ...atual, [campo]: valor } : atual))
    setErros((atual) => {
      const resto = { ...atual }
      delete resto[campo]
      return resto
    })
  }

  /** Só vai para a API o horário que a loja mexeu (a grade de exemplo, sem mudança, não vira horário). */
  const horarioMudou = formHorario !== null && JSON.stringify(formHorario) !== JSON.stringify(horario.salvo)

  async function salvar(): Promise<boolean> {
    if (!perfil) return true
    if (horarioMudou && formHorario) {
      const locais = validarForm(formHorario)
      if (temErros(locais)) {
        setErrosHorario(locais)
        toast.erro("Corrija os campos destacados e salve de novo.")
        return false
      }
    }
    setSalvando(true)
    try {
      const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
        // O horário não vai aqui: tem rota própria (/config/horario-loja) e o perfil o preserva.
        body: { ...perfil, ...textosOpcionais(perfil) },
      })
      if (response.ok) {
        if (horarioMudou && formHorario) {
          const h = await horario.salvar(formHorario)
          if (!h.ok) {
            setErrosHorario(h.erros)
            setGerais(h.gerais)
            toast.erro(h.rede ? "Não foi possível salvar. Verifique a conexão e tente de novo." : "Corrija os campos destacados e salve de novo.")
            return false
          }
          setErrosHorario(semErros())
        }
        setErros({})
        setGerais([])
        toast.sucesso("Dados da loja: salvo.")
        aoSalvar()
        return true
      }
      const r = errosPorCampo(error)
      setErros(r.campos)
      setGerais(r.gerais)
      toast.erro("Corrija os campos destacados e salve de novo.")
      return false
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
      return false
    } finally {
      setSalvando(false)
    }
  }

  useRegistrarSalvar(registrarSalvar, "perfil", salvar)

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Como a loja aparece para o cliente.
      </p>
      {falha ? (
        <p role="alert" className="text-sm text-danger">
          {falha}
        </p>
      ) : perfil === null ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      ) : (
        <>
          <CartaoPergunta titulo="Nome da loja" erro={erros.nome_exibicao}>
            {(p) => (
              <Input
                {...p}
                value={perfil.nome_exibicao}
                onChange={(e) => alterar("nome_exibicao", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="WhatsApp de contato"
            dica="Com DDD, de 10 a 15 dígitos."
            erro={erros.whatsapp_contato}
          >
            {(p) => (
              <Input
                {...p}
                inputMode="tel"
                value={perfil.whatsapp_contato}
                onChange={(e) => alterar("whatsapp_contato", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta titulo="Endereço" erro={erros.endereco}>
            {(p) => (
              <Input
                {...p}
                value={perfil.endereco}
                onChange={(e) => alterar("endereco", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Responder em áudio quando o cliente mandar áudio?"
            dica="A resposta em texto sempre vai junto, com preços e valores."
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="unica"
                opcoes={OPCOES_SIM_NAO}
                valor={perfil.responder_em_audio ? "sim" : "nao"}
                onChange={(v) => alterar("responder_em_audio", v === "sim")}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Emitimos nota fiscal?"
            dica="Não informado: o atendimento diz que o vendedor confirma."
            erro={erros.nota_fiscal}
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="unica"
                opcoes={OPCOES_NOTA_FISCAL}
                valor={notaFiscalParaOpcao(perfil.nota_fiscal)}
                onChange={(v) => alterar("nota_fiscal", opcaoParaNotaFiscal(v as OpcaoNotaFiscal))}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Observação da nota fiscal"
            dica="Ex.: só com CPF ou CNPJ, sem custo extra."
            erro={erros.nota_fiscal_observacao}
          >
            {(p) => (
              <Input
                {...p}
                value={perfil.nota_fiscal_observacao ?? ""}
                onChange={(e) => alterar("nota_fiscal_observacao", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Garantia do novo"
            dica="Ex.: 1 ano de garantia da Apple."
            ajuda="O atendimento repete o que estiver aqui."
            erro={erros.garantia_novo}
          >
            {(p) => (
              <Textarea
                {...p}
                value={perfil.garantia_novo ?? ""}
                onChange={(e) => alterar("garantia_novo", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Garantia do seminovo"
            dica="Ex.: 90 dias."
            ajuda="Vazio: o atendimento diz que o vendedor confirma."
            erro={erros.garantia_seminovo}
          >
            {(p) => (
              <Textarea
                {...p}
                value={perfil.garantia_seminovo ?? ""}
                onChange={(e) => alterar("garantia_seminovo", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Fazemos entrega por motoboy?"
            dica="Não: o atendimento diz que a retirada é na loja."
          >
            {(p) => (
              <GrupoOpcoes
                {...p}
                modo="unica"
                opcoes={OPCOES_SIM_NAO}
                valor={perfil.entrega_motoboy ? "sim" : "nao"}
                onChange={(v) => alterar("entrega_motoboy", v === "sim")}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Observação da entrega"
            dica="Ex.: só na cidade, taxa a combinar."
            erro={erros.entrega_observacao}
          >
            {(p) => (
              <Input
                {...p}
                value={perfil.entrega_observacao ?? ""}
                onChange={(e) => alterar("entrega_observacao", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Nome do atendente"
            dica="Ex.: Lucas."
            ajuda="Vazio: o atendimento se apresenta só como da equipe da loja."
            erro={erros.nome_atendente}
          >
            {(p) => (
              <Input
                {...p}
                value={perfil.nome_atendente ?? ""}
                onChange={(e) => alterar("nome_atendente", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Papel do atendente"
            dica="Ex.: especialista em iPhone."
            erro={erros.papel_atendente}
          >
            {(p) => (
              <Input
                {...p}
                value={perfil.papel_atendente ?? ""}
                onChange={(e) => alterar("papel_atendente", e.target.value)}
              />
            )}
          </CartaoPergunta>
          <CartaoPergunta
            titulo="Outras informações"
            dica="Ex.: embalagem, estacionamento, assistência."
            ajuda="Preço e promoção não entram aqui."
            erro={erros.outras_informacoes}
          >
            {(p) => (
              <>
                <Textarea
                  {...p}
                  maxLength={OUTRAS_INFORMACOES_MAX}
                  value={perfil.outras_informacoes ?? ""}
                  onChange={(e) => alterar("outras_informacoes", e.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  {(perfil.outras_informacoes ?? "").length}/{OUTRAS_INFORMACOES_MAX}
                </p>
              </>
            )}
          </CartaoPergunta>
          <CartaoPergunta titulo="Horários de funcionamento">
            {formHorario === null ? (
                horario.falha ? (
                  <p role="alert" className="text-sm text-danger">
                    {horario.falha}
                  </p>
                ) : (
                  <Skeleton className="h-8 w-full" />
                )
              ) : (
                <CamposHorarioLoja
                  form={formHorario}
                  erros={errosHorario}
                  textoAntigo={horario.textoAntigo}
                  somenteLeitura={false}
                  aoMudarDia={(i, parcial) => {
                    setFormHorario((atual) => (atual ? mudarDiaForm(atual, i, parcial) : atual))
                    setErrosHorario((atual) => limparErroDia(atual, i))
                  }}
                  aoMudarObservacao={(observacao) => {
                    setFormHorario((atual) => (atual ? { ...atual, observacao } : atual))
                    setErrosHorario((atual) => ({ ...atual, observacao: undefined }))
                  }}
                />
              )}
          </CartaoPergunta>
          {gerais.length > 0 ? (
            <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
              {gerais.map((g, i) => (
                <p key={i}>{g}</p>
              ))}
            </div>
          ) : null}
          {registrarSalvar ? null : (
            <div>
              <Button onClick={() => void salvar()} disabled={salvando}>
                {salvando ? "Salvando…" : "Salvar"}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
