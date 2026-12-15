import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { apiFalsa, LOJA } from "../apontamentos/fixtures"
import { RegrasEquipe, RegrasPainel } from "./regras-equipe"
import { Configuracoes } from "./configuracoes"

const REGRAS = [
  { id: "r1", texto: "Nunca ofereça modelos sem estoque.", apontamento_id: null, criado_em: "", atualizado_em: "" },
  { id: "r2", texto: "Não prometa desconto na primeira mensagem.", apontamento_id: null, criado_em: "", atualizado_em: "" },
]

describe("Regras da equipe (Configurações)", () => {
  it("lista as regras, só para leitura, sem título próprio no painel", async () => {
    render(<RegrasPainel lojaId={LOJA} cliente={apiFalsa([], REGRAS).cliente} />)
    expect(screen.queryByRole("heading", { name: "Regras da equipe" })).not.toBeInTheDocument()
    expect(await screen.findByText("Nunca ofereça modelos sem estoque.")).toBeInTheDocument()
    expect(screen.getByText("Não prometa desconto na primeira mensagem.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /editar|apagar|remover|adicionar/i })).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
  })

  it("sem regras, explica que a equipe ainda não escreveu nenhuma", async () => {
    render(<RegrasPainel lojaId={LOJA} cliente={apiFalsa([], []).cliente} />)
    expect(await screen.findByText("A equipe ainda não escreveu regras.")).toBeInTheDocument()
  })

  it("avisa quando não consegue carregar", async () => {
    const api = apiFalsa()
    api.forcar("GET /regras-equipe", 500, { erros: [{ caminho: "x", mensagem: "falhou" }] })
    render(<RegrasPainel lojaId={LOJA} cliente={api.cliente} />)
    expect(await screen.findByText("Não foi possível carregar as regras.")).toBeInTheDocument()
  })

  it("o cartão antigo segue com título e as regras", async () => {
    render(<RegrasEquipe lojaId={LOJA} cliente={apiFalsa([], REGRAS).cliente} />)
    expect(screen.getByRole("heading", { name: "Regras da equipe" })).toBeInTheDocument()
    expect(await screen.findByText("Nunca ofereça modelos sem estoque.")).toBeInTheDocument()
  })

  it("aparece na tela de Configurações", async () => {
    render(<Configuracoes lojaId={LOJA} cliente={apiFalsa([], REGRAS).cliente} />)
    expect(screen.getByRole("heading", { name: "Regras da equipe" })).toBeInTheDocument()
    expect(await screen.findByText("Nunca ofereça modelos sem estoque.")).toBeInTheDocument()
  })
})
