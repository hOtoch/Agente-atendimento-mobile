import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { criarCliente } from "@/lib/api";

import { Configuracoes } from "./configuracoes";

const LOJA = "00000000-0000-4000-8000-00000000de30";

const FOLLOWUP = {
  ligado: false,
  horas_por_etapa: {},
  max_tentativas: 2,
  intervalo_horas: 24,
  hora_inicio: "09:00",
  hora_fim: "18:00",
  max_dias_parado: 7,
};

const ERP = {
  configurada: false,
  provedor: "mercadophone",
  system_unit_id: null,
  filtro_loja: null,
  ativo: false,
  intervalo_min: 15,
  exportar_handoff: false,
  ultima_sincronizacao_em: null,
  ultimo_status: null,
  ultimo_relatorio: null,
};

const PERFIL = {
  nome_exibicao: "Loja Teste",
  tom_de_voz: "simpático",
  endereco: "Rua A, 1",
  horarios: { "Segunda a sexta": "9h às 18h" },
  whatsapp_contato: "5511999990000",
  responder_em_audio: true,
  entrega_motoboy: false,
  comandos_cliente_ativos: true,
};

function clienteFalso(perfil: Record<string, unknown> | null = PERFIL) {
  const puts: unknown[] = [];
  const fetchFalso = vi.fn(async (req: Request) => {
    const caminho = new URL(req.url).pathname;
    if (caminho.endsWith("/config/perfil")) {
      if (req.method === "PUT") {
        const corpo = await req.json();
        puts.push(corpo);
        return new Response(JSON.stringify(corpo), {
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(perfil), {
        headers: { "Content-Type": "application/json" },
      });
    }
    const corpo = caminho.endsWith("/erp") ? ERP : FOLLOWUP;
    return new Response(JSON.stringify(corpo), {
      headers: { "Content-Type": "application/json" },
    });
  });
  return { cliente: criarCliente("http://api.local", fetchFalso), puts };
}

describe("Configuracoes", () => {
  it("abre com os atalhos Minha loja (/onboarding) e Testar a IA (/simulador), cada um com uma frase", () => {
    render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />);
    for (const [titulo, href] of [
      ["Minha loja", "/onboarding"],
      ["Testar a IA", "/simulador"],
    ]) {
      expect(screen.getByRole("heading", { name: titulo })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: new RegExp(titulo) })).toHaveAttribute(
        "href",
        href,
      );
    }
  });

  it("tem o cartão que leva à página 'Como sua IA atende'", () => {
    render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />);
    expect(
      screen.getByRole("heading", { name: "Como sua IA atende" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Abrir Como sua IA atende" }),
    ).toHaveAttribute("href", "/configuracoes/atendimento");
  });

  it("mostra a seção de follow-up automático", async () => {
    render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />);
    expect(
      screen.getByRole("heading", { name: "Follow-up automático" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByLabelText("Máximo de tentativas"),
    ).toBeInTheDocument();
  });

  it("mostra a seção de conexão com o ERP", async () => {
    render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />);
    expect(
      screen.getByRole("heading", { name: "Conexão com o ERP" }),
    ).toBeInTheDocument();
    expect(await screen.findByLabelText("Unidade do ERP")).toBeInTheDocument();
  });

  it("mostra o comando do cliente ligado e desliga salvando o perfil inteiro", async () => {
    const { cliente, puts } = clienteFalso();
    render(<Configuracoes lojaId={LOJA} cliente={cliente} />);
    expect(
      screen.getByRole("heading", { name: "Comandos do cliente" }),
    ).toBeInTheDocument();
    const caixa = await screen.findByRole("checkbox", {
      name: /\/reset e \/ia/i,
    });
    expect(caixa).toBeChecked();
    await userEvent.click(caixa);
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toEqual({ ...PERFIL, comandos_cliente_ativos: false });
    expect(caixa).not.toBeChecked();
  });

  it("Comandos do cliente mostra a etiqueta Só para testes e o aviso de produção no ?", async () => {
    const { cliente } = clienteFalso();
    render(<Configuracoes lojaId={LOJA} cliente={cliente} />);
    expect(screen.getByText("Só para testes")).toBeInTheDocument();
    expect(screen.queryByText(/Em produção, desligue/)).not.toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Ajuda: Comandos do cliente" }),
    );
    expect(screen.getByText(/Em produção, desligue/)).toBeInTheDocument();
  });

  it("Como sua IA atende tem uma linha e o resto no ?", async () => {
    render(<Configuracoes lojaId={LOJA} cliente={clienteFalso().cliente} />);
    expect(screen.queryByText(/método de vendas da Power/)).not.toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Ajuda: Como sua IA atende" }),
    );
    expect(screen.getByText(/método de vendas da Power/)).toBeInTheDocument();
  });

  it("mostra desligado quando a loja já desligou", async () => {
    const { cliente } = clienteFalso({
      ...PERFIL,
      comandos_cliente_ativos: false,
    });
    render(<Configuracoes lojaId={LOJA} cliente={cliente} />);
    expect(
      await screen.findByRole("checkbox", { name: /\/reset e \/ia/i }),
    ).not.toBeChecked();
  });

  it("sem perfil gravado a opção fica bloqueada", async () => {
    const { cliente, puts } = clienteFalso(null);
    render(<Configuracoes lojaId={LOJA} cliente={cliente} />);
    expect(
      await screen.findByRole("checkbox", { name: /\/reset e \/ia/i }),
    ).toBeDisabled();
    expect(puts).toHaveLength(0);
  });
});
