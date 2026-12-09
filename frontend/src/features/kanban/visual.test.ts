import { describe, expect, it } from "vitest";

import { card } from "./fixtures";
import {
  ETAPAS_DA_EQUIPE,
  ETAPAS_DA_IA,
  MINUTOS_URGENCIA,
  canalDoLead,
  somaDaColuna,
  urgencia,
} from "./visual";

const AGORA = new Date("2026-12-08T15:00:00Z");
const haMin = (min: number) =>
  new Date(AGORA.getTime() - min * 60_000).toISOString();

describe("urgencia", () => {
  it("o limite é de 5 minutos", () => {
    expect(MINUTOS_URGENCIA).toBe(5);
  });

  it("aguardando vendedor há 18 e há 4 min: alta nos dois (a espera mais longa não é a única)", () => {
    expect(
      urgencia(
        card({
          id: "1",
          etapa: "com_o_vendedor",
          dono: "vendedor",
          etapa_desde: haMin(18),
        }),
        AGORA,
      ),
    ).toBe("alta");
    expect(
      urgencia(
        card({
          id: "2",
          etapa: "com_o_vendedor",
          dono: "vendedor",
          etapa_desde: haMin(4),
        }),
        AGORA,
      ),
    ).toBe("normal");
  });

  it("exatamente 5 min já é alta; 3 min é normal", () => {
    expect(
      urgencia(
        card({
          id: "1",
          etapa: "com_o_vendedor",
          dono: "vendedor",
          etapa_desde: haMin(5),
        }),
        AGORA,
      ),
    ).toBe("alta");
    expect(
      urgencia(
        card({
          id: "2",
          etapa: "com_o_vendedor",
          dono: "vendedor",
          etapa_desde: haMin(3),
        }),
        AGORA,
      ),
    ).toBe("normal");
  });

  it("Venda fechada é ok, qualquer que seja o dono ou o tempo", () => {
    expect(
      urgencia(
        card({
          id: "1",
          etapa: "venda_fechada",
          dono: "vendedor",
          etapa_desde: haMin(600),
        }),
        AGORA,
      ),
    ).toBe("ok");
  });

  it("com a IA ou com um vendedor definido é normal, mesmo parado há horas", () => {
    expect(
      urgencia(
        card({ id: "1", etapa: "novo_contato", etapa_desde: haMin(600) }),
        AGORA,
      ),
    ).toBe("normal");
    expect(
      urgencia(
        card({
          id: "2",
          etapa: "com_o_vendedor",
          dono: "vendedor:abc",
          etapa_desde: haMin(600),
        }),
        AGORA,
      ),
    ).toBe("normal");
  });
});

describe("somaDaColuna", () => {
  it("soma em centavos: R$ 3.099,00 + R$ 4.650,00 e um sem valor = 7749.00", () => {
    const leads = [
      card({ id: "1", etapa: "novo_contato", valor_estimado: "3099.00" }),
      card({ id: "2", etapa: "novo_contato", valor_estimado: "4650.00" }),
      card({ id: "3", etapa: "novo_contato" }),
    ];
    expect(somaDaColuna(leads)).toBe("7749.00");
  });

  it("sem nenhum valor (ou vazia): null", () => {
    expect(somaDaColuna([card({ id: "1", etapa: "novo_contato" })])).toBeNull();
    expect(somaDaColuna([])).toBeNull();
  });

  it("sem erro de ponto flutuante", () => {
    const leads = [
      card({ id: "1", etapa: "novo_contato", valor_estimado: "0.1" }),
      card({ id: "2", etapa: "novo_contato", valor_estimado: "0.2" }),
    ];
    expect(somaDaColuna(leads)).toBe("0.30");
  });
});

describe("lado da IA e da equipe", () => {
  it("três etapas da IA e duas da equipe, sem repetir", () => {
    expect(ETAPAS_DA_IA).toEqual([
      "novo_contato",
      "interesse_identificado",
      "interesse_qualificado",
    ]);
    expect(ETAPAS_DA_EQUIPE).toEqual(["com_o_vendedor", "venda_fechada"]);
  });
});

describe("canalDoLead", () => {
  it("whatsapp, web (inclusive o 'webchat' do servidor) e instagram: id e rótulo em português", () => {
    expect(canalDoLead("whatsapp")).toEqual({
      id: "whatsapp",
      rotulo: "WhatsApp",
    });
    expect(canalDoLead("webchat")).toEqual({ id: "web", rotulo: "Chat web" });
    expect(canalDoLead("web")).toEqual({ id: "web", rotulo: "Chat web" });
    expect(canalDoLead("instagram")).toEqual({
      id: "instagram",
      rotulo: "Instagram",
    });
  });

  it("canal desconhecido cai em 'outro' com rótulo genérico", () => {
    expect(canalDoLead("telegram")).toEqual({
      id: "outro",
      rotulo: "Outro canal",
    });
  });
});
