"use client"

import { useState, type FormEvent } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

export type Condicao = "novo" | "seminovo"

export type DadosAparelho = {
  modelo?: string
  marca?: string
  capacidadeGb?: number
  condicao?: Condicao
  cor?: string
}

type CampoObrigatorio = "modelo" | "marca" | "capacidade" | "estado"

export type FormularioAparelhoProps = {
  inicial: DadosAparelho
  marcas: string[]
  capacidadesGb: number[]
  modelosConhecidos: string[]
  /** Pendente: modelo, marca, capacidade e estado são obrigatórios. Importado: salva só o que mudou. */
  exigeTudo: boolean
  aoSalvar: (dados: DadosAparelho) => void | Promise<void>
  aoCancelar: () => void
  /** Campos que o servidor recusou: nomes dos campos ou códigos de motivo. */
  erroCampos?: string[]
}

const MENSAGEM: Record<CampoObrigatorio, string> = {
  modelo: "Informe o modelo",
  marca: "Escolha a marca",
  capacidade: "Escolha a capacidade",
  estado: "Escolha o estado",
}

const CAMPO_DO_CODIGO: Record<string, CampoObrigatorio> = {
  modelo: "modelo",
  modelo_incerto: "modelo",
  marca: "marca",
  marca_incerta: "marca",
  capacidade: "capacidade",
  capacidade_gb: "capacidade",
  capacidade_incerta: "capacidade",
  estado: "estado",
  condicao: "estado",
  estado_incerto: "estado",
}

const MAX_SUGESTOES = 5

const OPCOES_ESTADO = [
  { valor: "novo", rotulo: "Novo" },
  { valor: "seminovo", rotulo: "Seminovo" },
]

function camposDoServidor(codigos: string[] | undefined): CampoObrigatorio[] {
  const campos = (codigos ?? []).map((c) => CAMPO_DO_CODIGO[c]).filter((c): c is CampoObrigatorio => Boolean(c))
  return [...new Set(campos)]
}

/** Formulário do aparelho: confirmar um pendente (`exigeTudo`) ou corrigir um importado. */
export function FormularioAparelho({
  inicial,
  marcas,
  capacidadesGb,
  modelosConhecidos,
  exigeTudo,
  aoSalvar,
  aoCancelar,
  erroCampos,
}: FormularioAparelhoProps) {
  const [modelo, setModelo] = useState(inicial.modelo ?? "")
  const [marca, setMarca] = useState(inicial.marca ?? "")
  const [capacidade, setCapacidade] = useState(inicial.capacidadeGb != null ? String(inicial.capacidadeGb) : "")
  const [condicao, setCondicao] = useState<Condicao | null>(inicial.condicao ?? null)
  const [cor, setCor] = useState(inicial.cor ?? "")
  const [salvando, setSalvando] = useState(false)
  const [sugestoesAbertas, setSugestoesAbertas] = useState(true)
  // O que o servidor recusou vale até a pessoa mexer no campo; o resto vem da validação local.
  const [recusados, setRecusados] = useState<CampoObrigatorio[]>(() => camposDoServidor(erroCampos))
  const [faltando, setFaltando] = useState<CampoObrigatorio[]>([])

  const comErro = (campo: CampoObrigatorio) => recusados.includes(campo) || faltando.includes(campo)
  const erroDe = (campo: CampoObrigatorio) => (comErro(campo) ? MENSAGEM[campo] : undefined)
  function limpar(campo: CampoObrigatorio) {
    setRecusados((r) => r.filter((c) => c !== campo))
    setFaltando((f) => f.filter((c) => c !== campo))
  }

  const busca = modelo.trim().toLowerCase()
  const sugestoes =
    sugestoesAbertas && busca
      ? modelosConhecidos
          .filter((m) => m.toLowerCase().includes(busca) && m.toLowerCase() !== busca)
          .slice(0, MAX_SUGESTOES)
      : []

  const itensMarca = marcas.map((m) => ({ value: m, label: m }))
  const itensCapacidade = capacidadesGb.map((c) => ({ value: String(c), label: `${c} GB` }))

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (salvando) return
    const dados: DadosAparelho = {}
    const nomeLimpo = modelo.trim()
    const corLimpa = cor.trim()
    if (exigeTudo) {
      const falta: CampoObrigatorio[] = []
      if (!nomeLimpo) falta.push("modelo")
      if (!marca) falta.push("marca")
      if (!capacidade) falta.push("capacidade")
      if (!condicao) falta.push("estado")
      setFaltando(falta)
      if (falta.length) return
      dados.modelo = nomeLimpo
      dados.marca = marca
      dados.capacidadeGb = Number(capacidade)
      dados.condicao = condicao as Condicao
      if (corLimpa) dados.cor = corLimpa
    } else {
      if (nomeLimpo && nomeLimpo !== (inicial.modelo ?? "")) dados.modelo = nomeLimpo
      if (marca && marca !== (inicial.marca ?? "")) dados.marca = marca
      if (capacidade && capacidade !== (inicial.capacidadeGb != null ? String(inicial.capacidadeGb) : "")) {
        dados.capacidadeGb = Number(capacidade)
      }
      if (condicao && condicao !== inicial.condicao) dados.condicao = condicao
      if (corLimpa && corLimpa !== (inicial.cor ?? "")) dados.cor = corLimpa
    }
    setSalvando(true)
    try {
      await aoSalvar(dados)
    } finally {
      setSalvando(false)
    }
  }

  return (
    <form onSubmit={enviar} noValidate className="flex flex-col gap-4">
      <Campo label="Modelo" erro={erroDe("modelo")}>
        {(controle) => (
          <div className="flex flex-col gap-1">
            <Input
              {...controle}
              type="text"
              autoComplete="off"
              value={modelo}
              onChange={(e) => {
                setModelo(e.target.value)
                setSugestoesAbertas(true)
                limpar("modelo")
              }}
            />
            {sugestoes.length > 0 ? (
              <ul aria-label="Modelos conhecidos" className="flex flex-wrap gap-1">
                {sugestoes.map((m) => (
                  <li key={m}>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setModelo(m)
                        setSugestoesAbertas(false)
                        limpar("modelo")
                      }}
                    >
                      {m}
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        )}
      </Campo>

      <div className="grid gap-4 sm:grid-cols-2">
        <Campo label="Marca" erro={erroDe("marca")}>
          {(controle) => (
            <Select
              value={marca}
              items={itensMarca}
              onValueChange={(v) => {
                setMarca(String(v))
                limpar("marca")
              }}
            >
              <SelectTrigger {...controle} className="w-full">
                <SelectValue placeholder="Escolha" />
              </SelectTrigger>
              <SelectContent>
                {itensMarca.map((i) => (
                  <SelectItem key={i.value} value={i.value}>
                    {i.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </Campo>
        <Campo label="Capacidade" erro={erroDe("capacidade")}>
          {(controle) => (
            <Select
              value={capacidade}
              items={itensCapacidade}
              onValueChange={(v) => {
                setCapacidade(String(v))
                limpar("capacidade")
              }}
            >
              <SelectTrigger {...controle} className="w-full">
                <SelectValue placeholder="Escolha" />
              </SelectTrigger>
              <SelectContent>
                {itensCapacidade.map((i) => (
                  <SelectItem key={i.value} value={i.value}>
                    {i.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </Campo>
      </div>

      <GrupoOpcoes
        modo="unica"
        rotulo="Estado"
        opcoes={OPCOES_ESTADO}
        valor={condicao}
        erro={erroDe("estado")}
        onChange={(v) => {
          setCondicao(v as Condicao)
          limpar("estado")
        }}
      />

      <Campo label="Cor">
        {(controle) => <Input {...controle} type="text" value={cor} onChange={(e) => setCor(e.target.value)} />}
      </Campo>

      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" onClick={aoCancelar} disabled={salvando}>
          Cancelar
        </Button>
        <Button type="submit" disabled={salvando}>
          Salvar
        </Button>
      </div>
    </form>
  )
}
