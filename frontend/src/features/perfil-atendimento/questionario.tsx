"use client"

import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { ListaTextos } from "@/components/ui/lista-textos"

import type { CampoPerfil, FormPerfil } from "./formulario"
import {
  AJUDA_RAPPORT,
  AVISO_SEM_RAPPORT,
  CUMPRIMENTOS_MAX,
  CUMPRIMENTO_TAMANHO_MAX,
  DESPEDIDAS_MAX,
  DESPEDIDA_TAMANHO_MAX,
  FRASES_MAX,
  FRASE_TAMANHO_MAX,
  OPCOES_RAPPORT,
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
 * As 9 perguntas do "Como sua loja atende", em cartões com botões grandes. Controlado: quem usa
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
        dica={`Marque o que vale ou acrescente até ${DIFERENCIAIS_EXTRAS_MAX}.`}
        ajuda="Os itens que você acrescentar devem ter poucas palavras."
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
        dica={`Opcional: até ${EXPRESSOES_MAX}.`}
        ajuda={`Por exemplo, "show", "fechou" ou "tamo junto".`}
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

      <CartaoPergunta
        titulo="Como sua equipe cumprimenta o cliente"
        dica={`Opcional: até ${CUMPRIMENTOS_MAX} exemplos.`}
        ajuda="Escreva do jeito que a equipe fala de verdade."
        erro={erros.cumprimentos}
      >
        {(p) => (
          <ListaTextos
            {...comum}
            rotulo="Cumprimento"
            rotuloAdicionar="Adicionar cumprimento"
            placeholder="Ex.: Opa, tudo certo? Aqui é da Loja X"
            valor={valor.cumprimentos}
            onChange={(v) => onChange({ ...valor, cumprimentos: v })}
            max={CUMPRIMENTOS_MAX}
            tamanhoMax={CUMPRIMENTO_TAMANHO_MAX}
            aria-describedby={p["aria-describedby"]}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta
        titulo="Como sua equipe se despede"
        dica={`Opcional: até ${DESPEDIDAS_MAX} exemplos.`}
        erro={erros.despedidas}
      >
        {(p) => (
          <ListaTextos
            {...comum}
            rotulo="Despedida"
            rotuloAdicionar="Adicionar despedida"
            placeholder="Ex.: Qualquer coisa chama aqui, tamo junto!"
            valor={valor.despedidas}
            onChange={(v) => onChange({ ...valor, despedidas: v })}
            max={DESPEDIDAS_MAX}
            tamanhoMax={DESPEDIDA_TAMANHO_MAX}
            aria-describedby={p["aria-describedby"]}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta
        titulo="Frases típicas da sua equipe"
        dica={`Opcional: até ${FRASES_MAX} frases que a equipe costuma dizer.`}
        ajuda="Sem preços, números nem promoções."
        erro={erros.frases}
      >
        {(p) => (
          <ListaTextos
            {...comum}
            rotulo="Frase"
            rotuloAdicionar="Adicionar frase"
            placeholder="Ex.: Esse aqui tá saindo muito, quer que eu separe pra você?"
            valor={valor.frases}
            onChange={(v) => onChange({ ...valor, frases: v })}
            max={FRASES_MAX}
            tamanhoMax={FRASE_TAMANHO_MAX}
            aria-describedby={p["aria-describedby"]}
          />
        )}
      </CartaoPergunta>

      <CartaoPergunta titulo="A IA deve se adaptar ao jeito de cada cliente?" ajuda={AJUDA_RAPPORT}>
        {(p) => (
          <div className="flex flex-col gap-3">
            <GrupoOpcoes
              {...p}
              {...comum}
              modo="unica"
              opcoes={OPCOES_RAPPORT}
              valor={valor.rapport ? "sim" : "nao"}
              onChange={(v) => onChange({ ...valor, rapport: v === "sim" })}
            />
            {valor.rapport ? null : (
              <p role="note" className="rounded-lg bg-muted px-3 py-2 text-sm">
                {AVISO_SEM_RAPPORT}
              </p>
            )}
          </div>
        )}
      </CartaoPergunta>
    </div>
  )
}
