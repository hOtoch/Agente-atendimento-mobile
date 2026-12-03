"use client"

import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { ListaTextos } from "@/components/ui/lista-textos"

import type { CampoPerfil, FormPerfil } from "./formulario"
import {
  DIFERENCIAIS_EXTRAS_MAX,
  DIFERENCIAL_EXTRA_TAMANHO_MAX,
  EXPRESSAO_TAMANHO_MAX,
  EXPRESSOES_MAX,
  OPCOES_DIFERENCIAIS,
  OPCOES_EMOJI,
  OPCOES_RITMO,
  OPCOES_TOM,
} from "./rotulos"

/**
 * As 5 perguntas do "Como sua loja atende", em cartões com botões grandes. Controlado: quem usa
 * guarda o `FormPerfil` e os erros por campo (a aba do onboarding reaproveita este componente).
 */
export function QuestionarioAtendimento({
  valor,
  onChange,
  erros = {},
  desabilitado,
  somenteLeitura,
}: {
  valor: FormPerfil
  onChange: (proximo: FormPerfil) => void
  erros?: Partial<Record<CampoPerfil, string>>
  desabilitado?: boolean
  somenteLeitura?: boolean
}) {
  const comum = { desabilitado, somenteLeitura }
  return (
    <div className="flex flex-col gap-4">
      <CartaoPergunta titulo="Como sua loja fala com o cliente?" erro={erros.tom}>
        {(p) => (
          <GrupoOpcoes
            {...p}
            {...comum}
            modo="unica"
            opcoes={OPCOES_TOM}
            valor={valor.tom}
            onChange={(v) => onChange({ ...valor, tom: v })}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta titulo="Emojis nas mensagens?" erro={erros.emoji}>
        {(p) => (
          <GrupoOpcoes
            {...p}
            {...comum}
            modo="unica"
            opcoes={OPCOES_EMOJI}
            valor={valor.emoji}
            onChange={(v) => onChange({ ...valor, emoji: v })}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta titulo="Até chegar na oferta, como você prefere conversar?" erro={erros.ritmo}>
        {(p) => (
          <GrupoOpcoes
            {...p}
            {...comum}
            modo="unica"
            opcoes={OPCOES_RITMO}
            valor={valor.ritmo}
            onChange={(v) => onChange({ ...valor, ritmo: v })}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta
        titulo="O que diferencia sua loja?"
        dica={`Marque o que vale e, se quiser, acrescente até ${DIFERENCIAIS_EXTRAS_MAX} itens em poucas palavras.`}
        erro={erros.diferenciais ?? erros.diferenciais_extras}
      >
        {(p) => (
          <div className="flex flex-col gap-3">
            <GrupoOpcoes
              {...p}
              {...comum}
              modo="varias"
              opcoes={OPCOES_DIFERENCIAIS}
              valor={valor.diferenciais}
              onChange={(v) => onChange({ ...valor, diferenciais: v })}
            />
            <ListaTextos
              {...comum}
              rotulo="Diferencial"
              rotuloAdicionar="Adicionar diferencial"
              placeholder="Ex.: troca em até 7 dias"
              valor={valor.diferenciais_extras}
              onChange={(v) => onChange({ ...valor, diferenciais_extras: v })}
              max={DIFERENCIAIS_EXTRAS_MAX}
              tamanhoMax={DIFERENCIAL_EXTRA_TAMANHO_MAX}
              aria-describedby={p["aria-describedby"]}
            />
          </div>
        )}
      </CartaoPergunta>

      <CartaoPergunta
        titulo="Expressões que sua equipe usa"
        dica={`Opcional: até ${EXPRESSOES_MAX}, como "show", "fechou" ou "tamo junto".`}
        erro={erros.expressoes}
      >
        {(p) => (
          <ListaTextos
            {...comum}
            rotulo="Expressão"
            rotuloAdicionar="Adicionar expressão"
            valor={valor.expressoes}
            onChange={(v) => onChange({ ...valor, expressoes: v })}
            max={EXPRESSOES_MAX}
            tamanhoMax={EXPRESSAO_TAMANHO_MAX}
            aria-describedby={p["aria-describedby"]}
          />
        )}
      </CartaoPergunta>
    </div>
  )
}
