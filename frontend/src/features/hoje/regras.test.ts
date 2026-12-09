import { describe, expect, it } from "vitest";

import { card, colunas } from "@/features/kanban/fixtures";

import { funil, numerosDoDia, precisaDeVoce, quemAtende } from "./regras";

const AGORA = new Date("2026-12-08T15:00:00Z"); // 12h em Brasília
const VEND = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";

const clientes = () => [
  card({ id: "1", etapa: "novo_contato" }),
  card({ id: "2", etapa: "interesse_qualificado" }),
  card({
    id: "3",
    etapa: "com_o_vendedor",
    dono: "vendedor",
    etapa_desde: "2026-12-08T14:42:00Z",
  }),
  card({
    id: "4",
    etapa: "com_o_vendedor",
    dono: `vendedor:${VEND}`,
    vendedor_id: VEND,
  }),
  card({
    id: "5",
    etapa: "venda_fechada",
    dono: `vendedor:${VEND}`,
    etapa_desde: "2026-12-08T13:00:00Z",
    valor_estimado: "5180.00",
  }),
  card({
    id: "6",
    etapa: "venda_fechada",
    etapa_desde: "2026-12-07T13:00:00Z",
    valor_estimado: "2000.00",
  }),
];

describe("numerosDoDia", () => {
  it("6 clientes: 4 abertas, 2 com a IA, 1 aguardando, 1 fechada hoje e a soma dela", () => {
    expect(numerosDoDia(colunas(clientes()), AGORA)).toEqual({
      abertas: 4,
      comIa: 2,
      aguardando: 1,
      fechadasHoje: 1,
      somaFechadasHoje: "5180.00",
    });
  });

  it("fechamento às 23h50 de ontem em Brasília (já é hoje em UTC) não conta como hoje", () => {
    const leads = [
      card({
        id: "1",
        etapa: "venda_fechada",
        etapa_desde: "2026-12-08T02:50:00Z",
        valor_estimado: "100.00",
      }),
    ];
    const r = numerosDoDia(colunas(leads), AGORA);
    expect(r.fechadasHoje).toBe(0);
    expect(r.somaFechadasHoje).toBeNull();
  });

  it("fechamento às 0h10 de hoje em Brasília (03h10 UTC) conta como hoje", () => {
    const leads = [
      card({
        id: "1",
        etapa: "venda_fechada",
        etapa_desde: "2026-12-08T03:10:00Z",
      }),
    ];
    expect(numerosDoDia(colunas(leads), AGORA).fechadasHoje).toBe(1);
  });

  it("soma em centavos inteiros, sem float, ignorando fechadas sem valor", () => {
    const leads = [
      card({
        id: "1",
        etapa: "venda_fechada",
        etapa_desde: "2026-12-08T13:00:00Z",
        valor_estimado: "0.10",
      }),
      card({
        id: "2",
        etapa: "venda_fechada",
        etapa_desde: "2026-12-08T13:00:00Z",
        valor_estimado: "0.20",
      }),
      card({
        id: "3",
        etapa: "venda_fechada",
        etapa_desde: "2026-12-08T13:00:00Z",
      }),
    ];
    const r = numerosDoDia(colunas(leads), AGORA);
    expect(r.fechadasHoje).toBe(3);
    expect(r.somaFechadasHoje).toBe("0.30");
  });

  it("sem clientes: tudo zero e soma nula", () => {
    expect(numerosDoDia(colunas([]), AGORA)).toEqual({
      abertas: 0,
      comIa: 0,
      aguardando: 0,
      fechadasHoje: 0,
      somaFechadasHoje: null,
    });
  });
});

describe("precisaDeVoce", () => {
  it("só os aguardando vendedor, o de espera mais longa primeiro", () => {
    const leads = [
      card({
        id: "novo",
        etapa: "com_o_vendedor",
        dono: "vendedor",
        etapa_desde: "2026-12-08T14:56:00Z",
      }),
      card({ id: "ia", etapa: "novo_contato" }),
      card({
        id: "ana",
        etapa: "com_o_vendedor",
        dono: `vendedor:${VEND}`,
        vendedor_id: VEND,
      }),
      card({
        id: "antigo",
        etapa: "interesse_qualificado",
        dono: "vendedor",
        etapa_desde: "2026-12-08T14:42:00Z",
      }),
    ];
    expect(precisaDeVoce(colunas(leads)).map((l) => l.id)).toEqual([
      "antigo",
      "novo",
    ]);
  });

  it("não mexe nas colunas recebidas", () => {
    const cols = colunas([
      card({ id: "a", etapa: "novo_contato", dono: "vendedor" }),
    ]);
    precisaDeVoce(cols);
    expect(cols[0].leads).toHaveLength(1);
  });
});

describe("quemAtende", () => {
  it("conta IA e equipe (vendedor + aguardando) fora de Venda fechada", () => {
    expect(quemAtende(colunas(clientes()))).toEqual({ ia: 2, equipe: 2 });
  });
});

describe("funil", () => {
  it("uma linha por etapa, na ordem de ETAPAS, com rótulo e total", () => {
    const f = funil(colunas(clientes()));
    expect(f.map((e) => e.etapa)).toEqual([
      "novo_contato",
      "interesse_identificado",
      "interesse_qualificado",
      "com_o_vendedor",
      "venda_fechada",
    ]);
    expect(f.map((e) => e.total)).toEqual([1, 0, 1, 2, 2]);
    expect(f[0].rotulo).toBe("Novo contato");
  });

  it("etapa ausente nas colunas vira total 0", () => {
    expect(funil([]).every((e) => e.total === 0)).toBe(true);
  });
});
