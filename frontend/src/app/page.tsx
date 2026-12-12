import type { Metadata } from "next"

import { Landing } from "@/features/landing/landing"

// texto-longo-ok: descrição para buscadores, não aparece na página
export const metadata: Metadata = {
  description:
    "EquAItor atende o WhatsApp da sua loja de celulares: responde, qualifica e avalia a troca. O vendedor assume e fecha a venda.",
}

export default function Home() {
  return <Landing />
}
