"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { buttonVariants } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import type { Cliente } from "@/features/onboarding/grades";
import { api } from "@/lib/api";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/utils";

import { ErpConfig } from "./erp-config";
import { FollowupConfig } from "./followup-config";
import { HorarioIa } from "./horario-ia-cartao";
import { RegrasEquipe } from "./regras-equipe";

type PerfilGravado = components["schemas"]["PerfilSchema"];

/** Opção da loja: o cliente pode digitar `/reset` e `/ia` na conversa (salva ao marcar). */
function ComandosClienteConfig({
  cliente,
  lojaId,
}: {
  cliente: Cliente;
  lojaId: string;
}) {
  const toast = useToast();
  const [perfil, setPerfil] = useState<PerfilGravado | null | undefined>(
    undefined,
  );
  const [falha, setFalha] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const ajuda = useAjuda();

  useEffect(() => {
    let ativo = true;
    const erroCarga = "Não foi possível carregar esta opção.";
    cliente
      .GET("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
      })
      .then(({ data, response }) => {
        if (!ativo) return;
        if (!response.ok) setFalha(erroCarga);
        else setPerfil(data ?? null);
      })
      .catch(() => ativo && setFalha(erroCarga));
    return () => {
      ativo = false;
    };
  }, [cliente, lojaId]);

  async function alterar(ativos: boolean) {
    if (!perfil) return;
    setSalvando(true);
    try {
      const { response } = await cliente.PUT("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
        body: { ...perfil, comandos_cliente_ativos: ativos },
      });
      if (response.ok) {
        setPerfil({ ...perfil, comandos_cliente_ativos: ativos });
        toast.sucesso(
          ativos
            ? "Comandos do cliente ligados."
            : "Comandos do cliente desligados.",
        );
      } else {
        toast.erro("Não foi possível salvar. Tente de novo.");
      }
    } catch {
      toast.erro(
        "Não foi possível salvar. Verifique a conexão e tente de novo.",
      );
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <h2>Comandos do cliente</h2>
          <Badge variant="outline">Só para testes</Badge>
          <AjudaBotao
            rotulo="Comandos do cliente"
            aberta={ajuda.aberta}
            textoId={ajuda.textoId}
            aoAlternar={ajuda.alternar}
          />
        </CardTitle>
        <AjudaTexto id={ajuda.textoId} aberta={ajuda.aberta}>
          Permite que o cliente reinicie a conversa (/reset) ou devolva o
          atendimento à IA (/ia) pelo próprio canal. Em produção, desligue para
          não perder o histórico.
        </AjudaTexto>
        <CardDescription>
          Deixa o cliente digitar /reset e /ia na conversa.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {falha ? (
          <p role="alert" className="text-sm text-danger">
            {falha}
          </p>
        ) : perfil === undefined ? (
          <Skeleton aria-busy="true" className="h-6 w-full" />
        ) : (
          <Checkbox
            rotulo="Aceitar /reset e /ia digitados pelo cliente"
            descricao={
              perfil === null
                ? "Preencha os dados da loja no onboarding primeiro."
                : "Desligado, o texto segue como mensagem comum."
            }
            checked={perfil?.comandos_cliente_ativos ?? true}
            disabled={perfil === null || salvando}
            onCheckedChange={(marcado) => void alterar(marcado)}
          />
        )}
      </CardContent>
    </Card>
  );
}

/** Cartão que leva à página do perfil de atendimento ("Como sua IA atende"). */
function AtendimentoConfig() {
  const ajuda = useAjuda();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <h2>Como sua IA atende</h2>
          <AjudaBotao
            rotulo="Como sua IA atende"
            aberta={ajuda.aberta}
            textoId={ajuda.textoId}
            aoAlternar={ajuda.alternar}
          />
        </CardTitle>
        <AjudaTexto id={ajuda.textoId} aberta={ajuda.aberta}>
          Dê a voz da sua loja à IA: tom, emojis, diferenciais e, se quiser, o
          jeito da sua equipe a partir de conversas reais. O método de vendas da
          Power continua valendo.
        </AjudaTexto>
        <CardDescription>Tom, emojis e diferenciais da sua loja.</CardDescription>
      </CardHeader>
      <CardContent>
        <Link
          href="/configuracoes/atendimento"
          aria-label="Abrir Como sua IA atende"
          className={cn(buttonVariants({ variant: "outline" }))}
        >
          Abrir
        </Link>
      </CardContent>
    </Card>
  );
}

/** Atalho em cartão para outra tela: título, uma frase e o link. */
function Atalho({
  titulo,
  frase,
  href,
}: {
  titulo: string;
  frase: string;
  href: string;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>{titulo}</h2>
        </CardTitle>
        <CardDescription>{frase}</CardDescription>
      </CardHeader>
      <CardContent>
        <Link
          href={href}
          aria-label={`Abrir ${titulo}`}
          className={cn(buttonVariants({ variant: "outline" }))}
        >
          Abrir
        </Link>
      </CardContent>
    </Card>
  );
}

/** Tela Ajustes: atalhos para a loja e o Simulador, e as preferências da loja que não fazem parte do onboarding. */
export function Configuracoes({
  lojaId,
  cliente = api,
}: {
  lojaId: string;
  cliente?: Cliente;
}) {
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-6 md:grid-cols-2">
        <Atalho
          titulo="Minha loja"
          frase="Veja e ajuste os dados que a IA usa para atender."
          href="/onboarding"
        />
        <Atalho
          titulo="Testar a IA"
          frase="Converse com a IA como se fosse um cliente da sua loja."
          href="/simulador"
        />
      </div>
      <AtendimentoConfig />
      <HorarioIa cliente={cliente} lojaId={lojaId} />
      <FollowupConfig cliente={cliente} lojaId={lojaId} />
      <ComandosClienteConfig cliente={cliente} lojaId={lojaId} />
      <RegrasEquipe cliente={cliente} lojaId={lojaId} />
      <ErpConfig cliente={cliente} lojaId={lojaId} />
    </div>
  );
}
