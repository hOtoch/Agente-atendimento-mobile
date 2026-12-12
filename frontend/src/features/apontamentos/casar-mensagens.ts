import type { MensagemLead } from "@/lib/api"

type ItemDoChat = { id: string; lado: "cliente" | "atendente"; tipo: string; texto: string | null }

/**
 * Liga as mensagens que o chat do simulador mostra (ids locais, vindos do stream) às mensagens gravadas na
 * conversa (ids reais, de onde sai o apontamento). Só as que a IA escreveu entram no mapa.
 *
 * As respostas chegam ao chat na mesma ordem em que foram gravadas, então a n-ésima resposta do chat é a
 * n-ésima mensagem que não é do cliente. O tipo e o texto conferem a ligação: se não batem (resposta
 * perdida, chat de outra conversa), a mensagem fica de fora em vez de apontar a errada.
 */
export function casarMensagensDaIa(
  itens: readonly ItemDoChat[],
  mensagens: readonly MensagemLead[] | undefined,
): Map<string, MensagemLead> {
  const mapa = new Map<string, MensagemLead>()
  if (!mensagens) return mapa
  const respostas = mensagens.filter((m) => m.autor !== "cliente")
  let proxima = 0
  for (const item of itens) {
    if (item.lado !== "atendente") continue
    const gravada = respostas[proxima++]
    if (!gravada) break
    if (gravada.autor !== "ia" || gravada.tipo !== item.tipo) continue
    if (item.tipo === "texto" && (item.texto ?? "").trim() !== (gravada.texto ?? "").trim()) continue
    mapa.set(item.id, gravada)
  }
  return mapa
}
