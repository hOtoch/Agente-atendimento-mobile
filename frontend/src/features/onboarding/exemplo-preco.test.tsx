import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { criarCliente } from "@/lib/api";

import { ExemploPreco } from "./exemplo-preco";

const LOJA = "00000000-0000-4000-8000-00000000de30";
const ROTA = `/lojas/${LOJA}/config/preco/exemplo`;

const CORPO = {
  max_parcelas: 12,
  repassa_taxa: false,
  desconto_pix_tipo: "percentual",
  desconto_pix_valor: 5,
  aceita_entrada_mais_cartao: true,
  desconto_teto: 100,
  desconto_degrau: 50,
  oportunidade_ativa: false,
  oportunidade_dias_minimos: 0,
  oportunidade_valor: 0,
  oportunidade_conta_no_teto: false,
  regra_debito: "normal",
  desconto_debito_pct: 0,
  sem_juros_ate: 1,
};

const RESPOSTA = {
  preco: "3000.00",
  pix: "2850.00",
  debito: "3000.00",
  parcela_maxima: { parcelas: 12, valor_parcela: "250.00" },
  sem_juros: null,
  depende_de_taxas: false,
};

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

type Resp = { status?: number; corpo: unknown } | "rede";

function montar(
  resposta: Resp | ((corpo: Record<string, unknown>) => Promise<Resp> | Resp),
  corpo = CORPO,
) {
  const enviados: Record<string, unknown>[] = [];
  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url);
    if (pathname !== ROTA || req.method !== "POST") return json({}, 404);
    const enviado = (await req.json()) as Record<string, unknown>;
    enviados.push(enviado);
    const r =
      typeof resposta === "function" ? await resposta(enviado) : resposta;
    if (r === "rede") throw new TypeError("falha de rede");
    return json(r.corpo, r.status ?? 200);
  });
  const cliente = criarCliente("http://api.local", fetchFalso);
  const ui = (c: Record<string, unknown>) => (
    <ExemploPreco cliente={cliente} lojaId={LOJA} corpo={c} />
  );
  const r = render(ui(corpo));
  return {
    enviados,
    rerender: (c: Record<string, unknown>) => r.rerender(ui(c)),
  };
}

async function avancar(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("ExemploPreco", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("Pix 5% no formulário mostra R$ 2.850,00, sem salvar (só chama a rota de exemplo)", async () => {
    const { enviados } = montar({ corpo: RESPOSTA });
    await avancar(500);
    expect(await screen.findByText(/R\$\s2\.850,00/)).toBeInTheDocument();
    expect(enviados).toHaveLength(1);
    expect(enviados[0]).toMatchObject({
      desconto_pix_tipo: "percentual",
      desconto_pix_valor: 5,
      preco_exemplo: 3000,
    });
  });

  it("mostra o débito e a maior parcela: 12x de R$ 250,00", async () => {
    montar({ corpo: RESPOSTA });
    await avancar(500);
    expect(await screen.findByText(/12x de R\$\s250,00/)).toBeInTheDocument();
    expect(screen.getByText(/Débito/)).toBeInTheDocument();
  });

  it("sem débito na resposta, a linha do débito não aparece", async () => {
    montar({ corpo: { ...RESPOSTA, debito: null } });
    await avancar(500);
    await screen.findByText(/R\$\s2\.850,00/);
    expect(screen.queryByText(/Débito/)).not.toBeInTheDocument();
  });

  it("mostra 'sem juros em até Nx de R$ X' quando a resposta traz", async () => {
    montar({
      corpo: {
        ...RESPOSTA,
        sem_juros: { parcelas: 6, valor_parcela: "500.00" },
      },
    });
    await avancar(500);
    expect(
      await screen.findByText(/sem juros em até 6x de R\$\s500,00/i),
    ).toBeInTheDocument();
  });

  it("depende_de_taxas mostra o texto e o link para a etapa Taxas", async () => {
    montar({
      corpo: { ...RESPOSTA, parcela_maxima: null, depende_de_taxas: true },
    });
    await avancar(500);
    const link = await screen.findByRole("link", {
      name: /depende das taxas da maquininha/i,
    });
    expect(link).toHaveAttribute("href", "?passo=taxas");
  });

  it("sem depende_de_taxas não há link para Taxas", async () => {
    montar({ corpo: RESPOSTA });
    await avancar(500);
    await screen.findByText(/R\$\s2\.850,00/);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("422 mostra a mensagem de ajustar os campos e nenhum número", async () => {
    montar({
      status: 422,
      corpo: {
        erros: [
          { caminho: "max_parcelas", mensagem: "Informe de 1 a 21 parcelas." },
        ],
      },
    });
    await avancar(500);
    expect(
      await screen.findByText("Ajuste os campos destacados para ver o exemplo"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/R\$\s\d/)).not.toBeInTheDocument();
  });

  it("422 depois de um exemplo bom apaga os números antigos", async () => {
    let n = 0;
    const { rerender } = montar(() =>
      ++n === 1
        ? { corpo: RESPOSTA }
        : {
            status: 422,
            corpo: { erros: [{ caminho: "max_parcelas", mensagem: "x" }] },
          },
    );
    await avancar(500);
    await screen.findByText(/R\$\s2\.850,00/);
    rerender({ ...CORPO, max_parcelas: 99 });
    await avancar(500);
    expect(
      await screen.findByText("Ajuste os campos destacados para ver o exemplo"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/R\$\s2\.850,00/)).not.toBeInTheDocument();
  });

  it("erro de rede mostra 'Não foi possível calcular agora'", async () => {
    montar("rede");
    await avancar(500);
    expect(
      await screen.findByText("Não foi possível calcular agora"),
    ).toBeInTheDocument();
  });

  it("erro 500 também mostra 'Não foi possível calcular agora'", async () => {
    montar({ status: 500, corpo: {} });
    await avancar(500);
    expect(
      await screen.findByText("Não foi possível calcular agora"),
    ).toBeInTheDocument();
  });

  it("debounce: duas mudanças rápidas viram uma chamada, com o último valor", async () => {
    const { enviados, rerender } = montar({ corpo: RESPOSTA });
    await avancar(500);
    expect(enviados).toHaveLength(1);
    rerender({ ...CORPO, desconto_pix_valor: 6 });
    await avancar(200);
    rerender({ ...CORPO, desconto_pix_valor: 7 });
    await avancar(200);
    expect(enviados).toHaveLength(1);
    await avancar(300);
    expect(enviados).toHaveLength(2);
    expect(enviados[1]).toMatchObject({ desconto_pix_valor: 7 });
  });

  it("descarta a resposta antiga: só a última aparece", async () => {
    const liberar: Array<() => void> = [];
    const { rerender } = montar(
      (corpo) =>
        new Promise<Resp>((resolve) => {
          liberar.push(() =>
            resolve({
              corpo: {
                ...RESPOSTA,
                pix: corpo.desconto_pix_valor === 7 ? "2790.00" : "2820.00",
              },
            }),
          );
        }),
    );
    await avancar(500);
    rerender({ ...CORPO, desconto_pix_valor: 7 });
    await avancar(500);
    expect(liberar).toHaveLength(2);
    // a segunda (mais nova) responde primeiro; a primeira chega atrasada
    await act(async () => {
      liberar[1]();
      await vi.advanceTimersByTimeAsync(10);
    });
    await act(async () => {
      liberar[0]();
      await vi.advanceTimersByTimeAsync(10);
    });
    expect(screen.getByText(/R\$\s2\.790,00/)).toBeInTheDocument();
    expect(screen.queryByText(/R\$\s2\.820,00/)).not.toBeInTheDocument();
  });

  it("o preço de exemplo é editável (padrão R$ 3.000,00) e vai no corpo", async () => {
    const { enviados } = montar({ corpo: RESPOSTA });
    await avancar(500);
    const campo = screen.getByRole("textbox", { name: /preço de exemplo/i });
    expect(campo).toHaveValue("3.000,00");
    await userEvent.clear(campo);
    await userEvent.type(campo, "4000");
    await avancar(500);
    expect(enviados.at(-1)).toMatchObject({ preco_exemplo: 4000 });
  });

  it("preço de exemplo inválido vai cru e o 422 mostra a mensagem de ajustar", async () => {
    montar((corpo) =>
      corpo.preco_exemplo === "abc"
        ? {
            status: 422,
            corpo: {
              erros: [
                { caminho: "preco_exemplo", mensagem: "Informe um preço." },
              ],
            },
          }
        : { corpo: RESPOSTA },
    );
    await avancar(500);
    const campo = screen.getByRole("textbox", { name: /preço de exemplo/i });
    await userEvent.clear(campo);
    await userEvent.type(campo, "abc");
    await avancar(500);
    expect(
      await screen.findByText("Ajuste os campos destacados para ver o exemplo"),
    ).toBeInTheDocument();
  });

  it("explica no ? que a parcela usa a maior taxa entre as bandeiras", async () => {
    montar({ corpo: RESPOSTA })
    expect(screen.queryByText(/maior taxa entre as bandeiras/i)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Como o cliente vai ver" }))
    expect(screen.getByText(/maior taxa entre as bandeiras/i)).toBeInTheDocument()
  })
});
