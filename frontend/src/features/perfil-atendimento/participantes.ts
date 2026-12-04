/**
 * Participantes de uma conversa exportada do WhatsApp (.txt), só para o dono marcar qual é a loja.
 * O backend é a autoridade: ele lê o arquivo de novo e valida o nome escolhido. Aqui vale o mesmo
 * formato dele (`exportacao_whatsapp.py`: data com `/` ou `.`, nome de até 80 caracteres).
 */

const INVISIVEIS = /[‎‏‪-‮﻿]/g
const ESPACOS_ESTREITOS = /[  ]/g
const DATA_HORA = String.raw`\d{1,2}[/.]\d{1,2}[/.]\d{2,4},? \d{1,2}:\d{2}(?::\d{2})?(?: ?[AaPp]\.?[Mm]\.?)?`
const ANDROID = new RegExp(String.raw`^${DATA_HORA} - ([^:]{1,80}): `)
const IOS = new RegExp(String.raw`^\[${DATA_HORA}\] ([^:]{1,80}): `)

function limparNome(nome: string): string {
  return nome.trim().replace(/^~/, "").trim()
}

/** Nomes na ordem em que cada um fala pela primeira vez; vazio se não parece uma exportação. */
export function participantesDoTxt(texto: string): string[] {
  const nomes = new Set<string>()
  const limpo = texto.replace(INVISIVEIS, "").replace(ESPACOS_ESTREITOS, " ")
  for (const linha of limpo.split(/\r?\n/)) {
    const achou = IOS.exec(linha) ?? ANDROID.exec(linha)
    const nome = achou ? limparNome(achou[1]) : ""
    if (nome) nomes.add(nome)
  }
  return [...nomes]
}

/** Lê o arquivo escolhido como texto (`File.text()`, com `FileReader` onde ele não existe). */
export function lerTexto(arquivo: File): Promise<string> {
  if (typeof arquivo.text === "function") return arquivo.text()
  return new Promise((resolver, rejeitar) => {
    const leitor = new FileReader()
    leitor.onload = () => resolver(String(leitor.result ?? ""))
    leitor.onerror = () => rejeitar(leitor.error)
    leitor.readAsText(arquivo)
  })
}
