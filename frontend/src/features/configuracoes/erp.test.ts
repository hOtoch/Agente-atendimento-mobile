import { describe, expect, it } from "vitest"

import {
  avisosDasTaxas,
  corpoParaForm,
  estadoDaConexao,
  estadoDoErp,
  formatarRelatorio,
  formParaCorpo,
  passoInicial,
  PASSOS_ERP,
  precisaDePassos,
  rotuloMotivo,
  validarForm,
  type FormErp,
} from "./erp"

const SAIDA = {
  configurada: true,
  provedor: "mercadophone",
  system_unit_id: 12,
  filtro_loja: "Centro",
  ativo: true,
  intervalo_min: 30,
  exportar_handoff: true,
  usar_taxas_erp: true,
  taxas_do_erp: false,
  chave_configurada: false,
  chave_atualizada_em: null,
  ultima_sincronizacao_em: null,
  ultimo_status: null,
  ultimo_relatorio: null,
}

const VAZIA = { ...SAIDA, configurada: false, system_unit_id: null, filtro_loja: null, ativo: false, intervalo_min: 15, exportar_handoff: false }

describe("estadoDoErp", () => {
  it("conexão não salva é Não conectado, neutro, mesmo com última sincronização", () => {
    expect(estadoDoErp({ configurada: false }, null)).toEqual({ tom: "neutro", rotulo: "Não conectado" })
    expect(estadoDoErp({ configurada: false }, { status: "ok" })).toEqual({ tom: "neutro", rotulo: "Não conectado" })
  })

  it("salva e nunca sincronizou é Sem sincronizar, neutro", () => {
    expect(estadoDoErp({ configurada: true }, null)).toEqual({ tom: "neutro", rotulo: "Sem sincronizar" })
  })

  it("sincronização ok é Em dia, sucesso", () => {
    expect(estadoDoErp({ configurada: true }, { status: "ok" })).toEqual({ tom: "sucesso", rotulo: "Em dia" })
  })

  it("sincronização parcial é Com avisos, aviso", () => {
    expect(estadoDoErp({ configurada: true }, { status: "parcial" })).toEqual({ tom: "aviso", rotulo: "Com avisos" })
  })

  it("chave recusada é Chave recusada, perigo", () => {
    expect(estadoDoErp({ configurada: true }, { status: "chave_recusada" })).toEqual({
      tom: "perigo",
      rotulo: "Chave recusada",
    })
  })

  it("status desconhecido cai em Sem sincronizar", () => {
    expect(estadoDoErp({ configurada: true }, { status: "outro" })).toEqual({ tom: "neutro", rotulo: "Sem sincronizar" })
  })

  it("sincronização com erro é Falhou, perigo", () => {
    expect(estadoDoErp({ configurada: true }, { status: "erro" })).toEqual({ tom: "perigo", rotulo: "Falhou" })
  })
})

describe("erp", () => {
  it("converte a resposta da API em formulário e de volta", () => {
    const form = corpoParaForm(SAIDA)
    expect(form).toEqual({
      system_unit_id: "12",
      filtro_loja: "Centro",
      ativo: true,
      intervalo_min: "30",
      exportar_handoff: true,
      usar_taxas_erp: true,
    })
    expect(formParaCorpo(form)).toEqual({
      system_unit_id: 12,
      filtro_loja: "Centro",
      ativo: true,
      intervalo_min: 30,
      exportar_handoff: true,
      usar_taxas_erp: true,
    })
  })

  it("loja sem conexão vira formulário vazio com o intervalo padrão", () => {
    expect(corpoParaForm(VAZIA)).toEqual({
      system_unit_id: "",
      filtro_loja: "",
      ativo: false,
      intervalo_min: "15",
      exportar_handoff: false,
      usar_taxas_erp: true,
    })
  })

  it("a opção das taxas do ERP vai e volta como veio", () => {
    const form = corpoParaForm({ ...SAIDA, usar_taxas_erp: false })
    expect(form.usar_taxas_erp).toBe(false)
    expect(formParaCorpo(form).usar_taxas_erp).toBe(false)
    expect(formParaCorpo(form)).not.toHaveProperty("taxas_do_erp")
  })

  it("filtro vazio vai como null", () => {
    const form: FormErp = { ...corpoParaForm(SAIDA), filtro_loja: "   " }
    expect(formParaCorpo(form).filtro_loja).toBeNull()
  })

  it("valida a unidade (> 0) e o intervalo (5 a 1440)", () => {
    const base = corpoParaForm(SAIDA)
    expect(validarForm(base)).toEqual({})
    expect(validarForm({ ...base, system_unit_id: "" }).system_unit_id).toBeDefined()
    expect(validarForm({ ...base, system_unit_id: "0" }).system_unit_id).toBeDefined()
    expect(validarForm({ ...base, system_unit_id: "1,5" }).system_unit_id).toBeDefined()
    expect(validarForm({ ...base, intervalo_min: "4" }).intervalo_min).toMatch(/entre 5 e 1440/)
    expect(validarForm({ ...base, intervalo_min: "1441" }).intervalo_min).toBeDefined()
    expect(validarForm({ ...base, intervalo_min: "5" })).toEqual({})
    expect(validarForm({ ...base, intervalo_min: "1440" })).toEqual({})
  })

  it("traduz os motivos de descarte para português", () => {
    expect(rotuloMotivo("sem_preco")).toBe("Sem preço")
    expect(rotuloMotivo("nao_e_celular")).toBe("Não é celular")
    expect(rotuloMotivo("sku_duplicado")).toBe("SKU repetido")
    expect(rotuloMotivo("motivo_novo")).toBe("motivo_novo")
  })

  describe("formatarRelatorio", () => {
    it("sem relatório não mostra nada", () => {
      expect(formatarRelatorio(null)).toEqual({ linhas: [], erro: null })
    })

    it("formata os contadores, os descartes por motivo e a duração", () => {
      const r = formatarRelatorio({
        lidos: 2664,
        importados: 1087,
        outra_loja: 1500,
        descartados: 77,
        por_motivo: { sem_preco: 70, nao_e_celular: 7 },
        duracao_s: 21.34,
      })
      expect(r.erro).toBeNull()
      expect(r.linhas).toEqual([
        { rotulo: "Itens lidos do ERP", valor: "2.664", nivel: 0 },
        { rotulo: "Importados", valor: "1.087", nivel: 0 },
        { rotulo: "De outra loja", valor: "1.500", nivel: 0 },
        { rotulo: "Descartados", valor: "77", nivel: 0 },
        { rotulo: "Sem preço", valor: "70", nivel: 1 },
        { rotulo: "Não é celular", valor: "7", nivel: 1 },
        { rotulo: "Duração", valor: "21,3 s", nivel: 0 },
      ])
    })

    it("relatório de erro traz a mensagem e ainda mostra o que souber", () => {
      const r = formatarRelatorio({ erro: "ERP indisponível no momento: timeout", duracao_s: 15 })
      expect(r.erro).toBe("ERP indisponível no momento: timeout")
      expect(r.linhas).toEqual([{ rotulo: "Duração", valor: "15 s", nivel: 0 }])
    })

    it("o resultado das taxas vira uma linha e os avisos uma lista", () => {
      const relatorio = { taxas: { status: "aplicado", avisos: ["Sem débito.", "Falta o 7x."] } }
      expect(formatarRelatorio(relatorio).linhas).toEqual([
        { rotulo: "Taxas do cartão", valor: "Atualizadas do ERP", nivel: 0 },
      ])
      expect(avisosDasTaxas(relatorio)).toEqual(["Sem débito.", "Falta o 7x."])
      expect(avisosDasTaxas({ lidos: 1 })).toEqual([])
      expect(avisosDasTaxas(null)).toEqual([])
    })

    it("ignora campos desconhecidos e tipos errados", () => {
      const r = formatarRelatorio({ lidos: "muitos", produtos: 10, por_motivo: { sem_preco: "x" } })
      expect(r).toEqual({ linhas: [], erro: null })
    })
  })
})

describe("passo a passo do ERP", () => {
  const COM_TUDO = { ...SAIDA, chave_configurada: true }

  it("são quatro passos, na ordem: chave, teste, unidade e sincronização", () => {
    expect(PASSOS_ERP).toEqual(["Chave", "Testar", "Unidade", "Sincronizar"])
  })

  it("só chave e conexão salvas dispensam o passo a passo", () => {
    expect(precisaDePassos(COM_TUDO)).toBe(false)
    expect(precisaDePassos({ ...COM_TUDO, configurada: false })).toBe(true)
    expect(precisaDePassos({ ...COM_TUDO, chave_configurada: false })).toBe(true)
    expect(precisaDePassos({ ...SAIDA, configurada: false, chave_configurada: false })).toBe(true)
  })

  it("sem chave começa no passo 1; com a chave já guardada, no 2", () => {
    expect(passoInicial({ chave_configurada: false })).toBe(1)
    expect(passoInicial({ chave_configurada: true })).toBe(2)
  })

  it("o estado da conexão sai do status da última sincronização", () => {
    expect(estadoDaConexao(COM_TUDO)).toEqual({ tom: "neutro", rotulo: "Sem sincronizar" })
    expect(estadoDaConexao({ ...COM_TUDO, ultimo_status: "ok" })).toEqual({ tom: "sucesso", rotulo: "Em dia" })
    expect(estadoDaConexao({ ...COM_TUDO, ultimo_status: "chave_recusada" })).toEqual({
      tom: "perigo",
      rotulo: "Chave recusada",
    })
    expect(estadoDaConexao({ ...COM_TUDO, configurada: false })).toEqual({ tom: "neutro", rotulo: "Não conectado" })
  })

  // Revisão do PR #479 (2026-12-15): depois de "Remover chave" a conexão continua salva e com o último
  // status "ok", e o bloco mostrava "Em dia" com a sincronização parada.
  it("sem a chave é Não conectado, mesmo com a conexão salva e a última sincronização ok", () => {
    expect(estadoDaConexao({ ...COM_TUDO, chave_configurada: false, ultimo_status: "ok" })).toEqual({
      tom: "neutro",
      rotulo: "Não conectado",
    })
  })
})
