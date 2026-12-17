import { describe, expect, it } from "vitest"

import type { EventoMensagemNova } from "@/lib/api"

import { CARD_JOAO, CARD_MARIA, LEAD_MARIA, VENDEDOR_ANA, VENDEDOR_BRUNO, VENDEDORES, card, mensagem } from "./fixtures"
import {
  achatarConversas,
  aplicarDono,
  filtrarConversas,
  incorporarMensagem,
  interpretarDono,
  marcarComoVista,
  mensagemDeEvento,
  mesclarCard,
  opcoesDoFiltro,
  podeResponder,
  precisaDeVoce,
  separarPorPendencia,
} from "./regras"

describe("dono", () => {
  it("interpreta ia e vendedor", () => {
    expect(interpretarDono("ia")).toEqual({ tipo: "ia" })
    expect(interpretarDono(`vendedor:${VENDEDOR_ANA}`)).toEqual({ tipo: "vendedor", vendedorId: VENDEDOR_ANA })
  })

  it("`vendedor` sem id é a conversa aguardando vendedor", () => {
    expect(interpretarDono("vendedor")).toEqual({ tipo: "vendedor", vendedorId: null })
    expect(podeResponder("vendedor", VENDEDOR_ANA)).toBe(false)
  })

  it("só pode responder quando o dono é o vendedor atual", () => {
    expect(podeResponder("ia", VENDEDOR_ANA)).toBe(false)
    expect(podeResponder(`vendedor:${VENDEDOR_ANA}`, VENDEDOR_ANA)).toBe(true)
    expect(podeResponder(`vendedor:${VENDEDOR_ANA}`, "outro")).toBe(false)
    expect(podeResponder(`vendedor:${VENDEDOR_ANA}`, null)).toBe(false)
  })
})

describe("achatarConversas", () => {
  const colunas = [
    { etapa: "novo_contato" as const, nome: "Novo", leads: [CARD_JOAO] },
    { etapa: "interesse_qualificado" as const, nome: "Q", leads: [CARD_MARIA] },
  ]

  it("ordena pela atividade mais recente", () => {
    expect(achatarConversas(colunas, {}).map((c) => c.id)).toEqual([CARD_MARIA.id, CARD_JOAO.id])
  })

  it("ordena pela última mensagem, e na falta dela pela criação do cliente", () => {
    const antigoQueEscreveuAgora = card({ id: "a", criado_em: "2026-11-01T10:00:00Z", ultima_mensagem_em: "2026-11-20T15:00:00Z" })
    const novoSemMensagem = card({ id: "b", criado_em: "2026-11-20T14:00:00Z" })
    const novoComMensagemAntiga = card({ id: "c", criado_em: "2026-11-20T13:00:00Z", ultima_mensagem_em: "2026-11-20T13:30:00Z" })
    const cols = [{ etapa: "novo_contato" as const, nome: "Novo", leads: [novoComMensagemAntiga, novoSemMensagem, antigoQueEscreveuAgora] }]
    expect(achatarConversas(cols, {}).map((c) => c.id)).toEqual(["a", "b", "c"])
  })

  it("mudar de etapa não reordena a lista", () => {
    const a = card({ id: "a", criado_em: "2026-11-20T10:00:00Z", ultima_mensagem_em: "2026-11-20T11:00:00Z", etapa_desde: "2026-11-20T23:00:00Z" })
    const b = card({ id: "b", criado_em: "2026-11-20T10:00:00Z", ultima_mensagem_em: "2026-11-20T12:00:00Z", etapa_desde: "2026-11-20T09:00:00Z" })
    const cols = [{ etapa: "novo_contato" as const, nome: "Novo", leads: [a, b] }]
    expect(achatarConversas(cols, {}).map((c) => c.id)).toEqual(["b", "a"])
  })

  it("atividade vinda de mensagens nova sobrescreve a base", () => {
    const ordem = achatarConversas(colunas, { [CARD_JOAO.id]: "2026-11-20T20:00:00Z" })
    expect(ordem.map((c) => c.id)).toEqual([CARD_JOAO.id, CARD_MARIA.id])
  })
})

describe("aplicarDono", () => {
  it("atualiza dono e nome do vendedor", () => {
    const novo = aplicarDono(
      CARD_MARIA,
      { evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "x" },
      VENDEDORES,
    )
    expect(novo.dono).toBe(`vendedor:${VENDEDOR_ANA}`)
    expect(novo.vendedor_id).toBe(VENDEDOR_ANA)
    expect(novo.vendedor_nome).toBe("Ana Paula")
  })

  it("devolver limpa o vendedor", () => {
    const com = card({ id: "x", dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Paula" })
    const novo = aplicarDono(com, { evento: "DonoMudou", lead_id: "x", dono: "ia", vendedor_id: null, em: "x" }, VENDEDORES)
    expect(novo).toMatchObject({ dono: "ia", vendedor_id: null, vendedor_nome: null })
  })
})

describe("mensagemDeEvento", () => {
  it("converte o evento SSE numa mensagem sem id do servidor", () => {
    const evento: EventoMensagemNova = {
      evento: "MensagemNova",
      lead_id: LEAD_MARIA,
      conversa_id: "c1",
      autor: "cliente",
      direcao: "entrada",
      tipo: "texto",
      texto: "Oi",
      midia_url: null,
      em: "2026-11-20T12:05:00Z",
    }
    const m = mensagemDeEvento(evento, 7)
    expect(m).toMatchObject({ id: "sse-7", autor: "cliente", texto: "Oi", criada_em: "2026-11-20T12:05:00Z" })
  })
})

describe("incorporarMensagem", () => {
  const base = [mensagem({ id: "m1", autor: "cliente", texto: "Oi" })]

  it("acrescenta mensagem nova", () => {
    const novo = incorporarMensagem(base, mensagem({ id: "sse-1", autor: "ia", texto: "Olá" }))
    expect(novo.map((m) => m.id)).toEqual(["m1", "sse-1"])
  })

  it("ignora id repetido", () => {
    expect(incorporarMensagem(base, base[0])).toBe(base)
  })

  it("eco do SSE da mensagem que o vendedor acabou de enviar não duplica", () => {
    const enviada = mensagem({ id: "real-1", autor: "vendedor", texto: "Bom dia", criada_em: "2026-11-20T12:10:00Z" })
    const comEnvio = incorporarMensagem(base, enviada)
    const eco = mensagem({ id: "sse-2", autor: "vendedor", texto: "Bom dia", criada_em: "2026-11-20T12:10:02Z" })
    expect(incorporarMensagem(comEnvio, eco)).toBe(comEnvio)
  })

  it("se o SSE chega antes da resposta do POST, a mensagem real substitui a do SSE", () => {
    const eco = mensagem({ id: "sse-2", autor: "vendedor", texto: "Bom dia", criada_em: "2026-11-20T12:10:02Z" })
    const comEco = incorporarMensagem(base, eco)
    const enviada = mensagem({ id: "real-1", autor: "vendedor", texto: "Bom dia", criada_em: "2026-11-20T12:10:00Z" })
    const final = incorporarMensagem(comEco, enviada)
    expect(final.map((m) => m.id)).toEqual(["m1", "real-1"])
  })

  it("mensagens iguais do cliente em sequência são ambas mantidas", () => {
    const a = incorporarMensagem(base, mensagem({ id: "sse-3", autor: "cliente", texto: "Oi" }))
    const b = incorporarMensagem(a, mensagem({ id: "sse-4", autor: "cliente", texto: "Oi" }))
    expect(b).toHaveLength(3)
  })

  it("mesmo texto fora da janela de tempo não é eco", () => {
    const antiga = mensagem({ id: "real-1", autor: "vendedor", texto: "ok", criada_em: "2026-11-20T12:00:00Z" })
    const nova = mensagem({ id: "sse-5", autor: "vendedor", texto: "ok", criada_em: "2026-11-20T12:30:00Z" })
    expect(incorporarMensagem([antiga], nova)).toHaveLength(2)
  })
})

const PEND = { nova: false, nao_vistas: 0, aguardando_sem_vendedor: false, nova_do_vendedor: false }

describe("Precisa de você", () => {
  it("Nova, mensagens não vistas e aguardando sem vendedor precisam de você", () => {
    expect(precisaDeVoce({ ...PEND, nova: true })).toBe(true)
    expect(precisaDeVoce({ ...PEND, nao_vistas: 2 })).toBe(true)
    expect(precisaDeVoce({ ...PEND, aguardando_sem_vendedor: true })).toBe(true)
  })

  it("a Nova do vendedor (visão do gerente) não entra no bloco", () => {
    expect(precisaDeVoce({ ...PEND, nova_do_vendedor: true })).toBe(false)
    expect(precisaDeVoce(PEND)).toBe(false)
  })

  it("separa o bloco do resto mantendo a ordem", () => {
    const a = card({ id: "a" })
    const b = card({ id: "b", pendencia: { ...PEND, nova: true } })
    const c = card({ id: "c", pendencia: { ...PEND, nao_vistas: 1 } })
    const { precisam, demais } = separarPorPendencia([a, b, c])
    expect(precisam.map((x) => x.id)).toEqual(["b", "c"])
    expect(demais.map((x) => x.id)).toEqual(["a"])
  })
})

describe("filtro do gerente", () => {
  const ana = card({ id: "a", vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Paula", dono: `vendedor:${VENDEDOR_ANA}` })
  const bruno = card({ id: "b", vendedor_id: VENDEDOR_BRUNO, vendedor_nome: "Bruno Reis", dono: `vendedor:${VENDEDOR_BRUNO}` })
  const ia = card({ id: "i" })
  const todas = [ana, bruno, ia]

  it("Todas não recorta", () => {
    expect(filtrarConversas(todas, "todas", VENDEDOR_ANA)).toEqual(todas)
  })

  it("Minhas: só as atribuídas ao vendedor do login", () => {
    expect(filtrarConversas(todas, "minhas", VENDEDOR_ANA).map((c) => c.id)).toEqual(["a"])
    expect(filtrarConversas(todas, "minhas", null)).toEqual([])
  })

  it("um vendedor: só as atribuídas a ele", () => {
    expect(filtrarConversas(todas, VENDEDOR_BRUNO, VENDEDOR_ANA).map((c) => c.id)).toEqual(["b"])
  })

  it("opções: Todas, Minhas (com vendedor ligado) e os outros vendedores", () => {
    const opcoes = opcoesDoFiltro({ vendedores: VENDEDORES, conversas: todas, vendedorDoLogin: VENDEDOR_ANA })
    expect(opcoes.map((o) => o.rotulo)).toEqual(["Todas", "Minhas", "Bruno Reis"])
    expect(opcoes.map((o) => o.valor)).toEqual(["todas", "minhas", VENDEDOR_BRUNO])
  })

  it("sem vendedor ligado ao login não há 'Minhas'; vendedor inativo com conversa aparece, sem conversa não", () => {
    const inativoComConversa = card({ id: "x", vendedor_id: "ffffffff-ffff-4fff-8fff-ffffffffffff", vendedor_nome: "Carlos Inativo" })
    const opcoes = opcoesDoFiltro({ vendedores: VENDEDORES, conversas: [inativoComConversa], vendedorDoLogin: null })
    expect(opcoes.map((o) => o.rotulo)).toEqual(["Todas", "Ana Paula", "Bruno Reis", "Carlos Inativo"])
    expect(opcoesDoFiltro({ vendedores: VENDEDORES, conversas: [], vendedorDoLogin: null }).map((o) => o.rotulo)).toEqual([
      "Todas",
      "Ana Paula",
      "Bruno Reis",
    ])
  })

  it("vendedor que só aparece nos cards (config indisponível) entra pelo nome do card", () => {
    const opcoes = opcoesDoFiltro({ vendedores: [], conversas: [bruno], vendedorDoLogin: null })
    expect(opcoes.map((o) => o.rotulo)).toEqual(["Todas", "Bruno Reis"])
  })
})

describe("visto e pendência local", () => {
  it("marcarComoVista zera a Nova e o contador, e mantém o resto", () => {
    const c = card({ id: "a", pendencia: { nova: true, nao_vistas: 2, aguardando_sem_vendedor: true, nova_do_vendedor: true } })
    expect(marcarComoVista(c).pendencia).toEqual({
      nova: false,
      nao_vistas: 0,
      aguardando_sem_vendedor: true,
      nova_do_vendedor: true,
    })
  })

  it("mesclarCard não sobrescreve a pendência da lista com o card vazio de assumir/devolver", () => {
    const atual = card({
      id: "a",
      ultima_mensagem_em: "2026-11-20T15:00:00Z",
      pendencia: { nova: false, nao_vistas: 0, aguardando_sem_vendedor: false, nova_do_vendedor: true },
    })
    const devolvido = card({ id: "a", dono: "ia", vendedor_id: VENDEDOR_ANA, ultima_mensagem_em: null })
    const novo = mesclarCard(atual, devolvido)
    expect(novo.pendencia.nova_do_vendedor).toBe(true)
    expect(novo.ultima_mensagem_em).toBe("2026-11-20T15:00:00Z")
    expect(novo.dono).toBe("ia")
  })

  it("mesclarCard recalcula o 'aguardando sem vendedor' pelo dono novo", () => {
    const atual = card({ id: "a", dono: "vendedor", pendencia: { ...PEND, aguardando_sem_vendedor: true } })
    const assumido = card({ id: "a", dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA })
    expect(mesclarCard(atual, assumido).pendencia.aguardando_sem_vendedor).toBe(false)
    const aguardando = card({ id: "a", dono: "vendedor" })
    expect(mesclarCard(card({ id: "a" }), aguardando).pendencia.aguardando_sem_vendedor).toBe(true)
  })

  it("aplicarDono para mim vira Nova; para outro vendedor zera a minha pendência", () => {
    const base = card({ id: "a", pendencia: { ...PEND, nao_vistas: 2 } })
    const paraMim = aplicarDono(
      base,
      { evento: "DonoMudou", lead_id: "a", dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "x" },
      VENDEDORES,
      VENDEDOR_ANA,
    )
    expect(paraMim.pendencia.nova).toBe(true)
    const paraOutro = aplicarDono(
      paraMim,
      { evento: "DonoMudou", lead_id: "a", dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, em: "x" },
      VENDEDORES,
      VENDEDOR_ANA,
    )
    expect(paraOutro.pendencia).toEqual(PEND)
  })

  it("aplicarDono para aguardando sem vendedor liga o aviso, e assumir o desliga", () => {
    const aguardando = aplicarDono(
      card({ id: "a" }),
      { evento: "DonoMudou", lead_id: "a", dono: "vendedor", vendedor_id: null, em: "x" },
      VENDEDORES,
      VENDEDOR_ANA,
    )
    expect(aguardando.pendencia.aguardando_sem_vendedor).toBe(true)
    const assumido = aplicarDono(
      aguardando,
      { evento: "DonoMudou", lead_id: "a", dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "x" },
      VENDEDORES,
      VENDEDOR_ANA,
    )
    expect(assumido.pendencia.aguardando_sem_vendedor).toBe(false)
  })
})
