"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { AjudaCampo } from "@/components/ui/ajuda-campo";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Campo } from "@/components/ui/campo";
import { formatarValor } from "@/features/kanban/regras";
import type { Cliente } from "./grades";
import type { components } from "@/lib/api/schema";

import { parseNumero } from "./conversores";

type Exemplo = components["schemas"]["ExemploPrecoSchema"];

/** Espera depois da última mudança do formulário antes de pedir o cálculo ao servidor. */
const ESPERA_MS = 400;
const PRECO_PADRAO = "3.000,00";

/** "ok": há números; "ajustar": 422 (formulário inválido); "falha": rede ou erro do servidor. */
type Situacao =
  | { tipo: "calculando" }
  | { tipo: "ok"; exemplo: Exemplo }
  | { tipo: "ajustar" }
  | { tipo: "falha" };

function dinheiro(valor: string | null | undefined): string {
  return (valor ? formatarValor(valor) : null) ?? "—";
}

function Linha({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-sm text-muted-foreground">{rotulo}</dt>
      <dd className="font-mono text-sm font-semibold">{valor}</dd>
    </div>
  );
}

/**
 * "Como o cliente vai ver": o exemplo calculado pelo servidor (a mesma conta da IA) com o
 * formulário como está na tela, sem salvar. O cálculo nunca é refeito aqui.
 * `corpo` são os campos de `PrecoSchema`; o preço de exemplo é editável dentro do cartão.
 */
export function ExemploPreco({
  cliente,
  lojaId,
  corpo,
  hrefTaxas = "?passo=taxas",
}: {
  cliente: Cliente;
  lojaId: string;
  corpo: Record<string, unknown>;
  hrefTaxas?: string;
}) {
  const [precoTexto, setPrecoTexto] = useState(PRECO_PADRAO);
  const [situacao, setSituacao] = useState<Situacao>({ tipo: "calculando" });
  // só a resposta do último pedido vale: as que chegam atrasadas são descartadas
  const ultimo = useRef(0);
  const chave = JSON.stringify(corpo);

  useEffect(() => {
    const preco = parseNumero(precoTexto) ?? precoTexto.trim();
    const enviado = {
      ...(JSON.parse(chave) as Record<string, unknown>),
      preco_exemplo: preco,
    };
    const meu = ++ultimo.current;
    const espera = setTimeout(() => {
      cliente
        .POST("/lojas/{loja_id}/config/preco/exemplo", {
          params: { path: { loja_id: lojaId } },
          // o formulário pode estar inválido de propósito: a API aponta os campos (422)
          body: enviado as never,
        })
        .then(({ data, response }) => {
          if (meu !== ultimo.current) return;
          if (response.ok && data) setSituacao({ tipo: "ok", exemplo: data });
          else
            setSituacao({
              tipo: response.status === 422 ? "ajustar" : "falha",
            });
        })
        .catch(() => {
          if (meu === ultimo.current) setSituacao({ tipo: "falha" });
        });
    }, ESPERA_MS);
    return () => clearTimeout(espera);
  }, [cliente, lojaId, chave, precoTexto]);

  const exemplo = situacao.tipo === "ok" ? situacao.exemplo : null;

  return (
    <Card
      data-slot="exemplo-preco"
      aria-labelledby="exemplo-preco-titulo"
      role="region"
    >
      <CardHeader>
        <h3
          id="exemplo-preco-titulo"
          className="font-heading text-base font-semibold"
        >
          Como o cliente vai ver
        </h3>
        <AjudaCampo rotulo="Como o cliente vai ver">
          A mesma conta que a IA faz, sem desconto nem troca. A parcela usa a maior taxa entre as bandeiras
          da maquininha.
        </AjudaCampo>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Campo label="Preço de exemplo (R$)">
          {(p) => (
            <Input
              {...p}
              inputMode="decimal"
              className="font-mono sm:max-w-48"
              value={precoTexto}
              onChange={(e) => setPrecoTexto(e.target.value)}
            />
          )}
        </Campo>
        <div aria-live="polite" className="flex flex-col gap-2">
          {situacao.tipo === "ajustar" ? (
            <p className="text-sm text-muted-foreground">
              Ajuste os campos destacados para ver o exemplo
            </p>
          ) : situacao.tipo === "falha" ? (
            <p className="text-sm text-danger">
              Não foi possível calcular agora
            </p>
          ) : exemplo ? (
            <>
              <dl className="flex flex-col gap-1">
                <Linha rotulo="Pix/dinheiro" valor={dinheiro(exemplo.pix)} />
                {exemplo.debito ? (
                  <Linha rotulo="Débito" valor={dinheiro(exemplo.debito)} />
                ) : null}
                {exemplo.parcela_maxima ? (
                  <Linha
                    rotulo="Maior parcela"
                    valor={`${exemplo.parcela_maxima.parcelas}x de ${dinheiro(exemplo.parcela_maxima.valor_parcela)}`}
                  />
                ) : null}
              </dl>
              {exemplo.sem_juros ? (
                <p className="text-sm">
                  Sem juros em até {exemplo.sem_juros.parcelas}x de{" "}
                  {dinheiro(exemplo.sem_juros.valor_parcela)}
                </p>
              ) : null}
              {exemplo.depende_de_taxas ? (
                <p className="text-sm text-muted-foreground">
                  <Link
                    href={hrefTaxas}
                    className="underline underline-offset-2"
                  >
                    Depende das taxas da maquininha
                  </Link>
                </p>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-muted-foreground">Calculando…</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
