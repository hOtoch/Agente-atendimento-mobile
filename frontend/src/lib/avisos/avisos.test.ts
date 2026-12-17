import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  CHAVE_AVISOS_SILENCIADOS,
  criarBipe,
  decidirAviso,
  gravarSilenciado,
  lerSilenciado,
  notificar,
  pedirPermissao,
  permissaoDeNotificacao,
  semContadorNoTitulo,
  tituloComPendencias,
} from "./avisos"

describe("título da aba", () => {
  it("com pendências vira '(N) título'; sem, fica o título", () => {
    expect(tituloComPendencias("Conversas · EquAItor", 2)).toBe("(2) Conversas · EquAItor")
    expect(tituloComPendencias("Conversas · EquAItor", 0)).toBe("Conversas · EquAItor")
  })

  it("não empilha o número: troca o que já estava", () => {
    expect(tituloComPendencias("(2) Conversas · EquAItor", 3)).toBe("(3) Conversas · EquAItor")
    expect(tituloComPendencias("(2) Conversas · EquAItor", 0)).toBe("Conversas · EquAItor")
    expect(semContadorNoTitulo("(12) Hoje")).toBe("Hoje")
    expect(semContadorNoTitulo("Hoje")).toBe("Hoje")
  })
})

describe("decidirAviso", () => {
  const base = { anteriores: ["a"], atuais: ["a"], mensagensDeClientes: new Set<string>(), leadAberto: null }

  it("sem conversa nova e sem mensagem do cliente: não avisa", () => {
    expect(decidirAviso(base).avisar).toBe(false)
  })

  it("o total aumentou (conversa nova para mim): avisa", () => {
    expect(decidirAviso({ ...base, atuais: ["b", "a"] })).toEqual({ avisar: true, novas: 1 })
  })

  it("o total diminuiu: não avisa", () => {
    expect(decidirAviso({ ...base, atuais: [] }).avisar).toBe(false)
  })

  it("mensagem do cliente numa conversa que já estava na lista, fechada: avisa mesmo com o total igual", () => {
    expect(decidirAviso({ ...base, mensagensDeClientes: new Set(["a"]) }).avisar).toBe(true)
  })

  it("mensagem do cliente na conversa aberta: não avisa", () => {
    expect(decidirAviso({ ...base, mensagensDeClientes: new Set(["a"]), leadAberto: "a" }).avisar).toBe(false)
  })

  it("conversa nova que é a aberta (o visto ainda não chegou): não avisa", () => {
    expect(decidirAviso({ ...base, atuais: ["b", "a"], leadAberto: "b" }).avisar).toBe(false)
  })

  it("mensagem de uma conversa que não precisa de mim (fora da lista): não avisa", () => {
    expect(decidirAviso({ ...base, mensagensDeClientes: new Set(["z"]) }).avisar).toBe(false)
  })
})

describe("silenciar", () => {
  beforeEach(() => localStorage.clear())

  it("começa sem silêncio, grava e lê no navegador", () => {
    expect(lerSilenciado()).toBe(false)
    gravarSilenciado(true)
    expect(localStorage.getItem(CHAVE_AVISOS_SILENCIADOS)).toBe("1")
    expect(lerSilenciado()).toBe(true)
    gravarSilenciado(false)
    expect(lerSilenciado()).toBe(false)
  })

  it("storage bloqueado: não quebra, vale até recarregar", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("bloqueado")
    })
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("bloqueado")
    })
    expect(() => gravarSilenciado(true)).not.toThrow()
    expect(lerSilenciado()).toBe(true)
    vi.restoreAllMocks()
    gravarSilenciado(false)
  })
})

describe("bipe (Web Audio)", () => {
  type Falso = { start: ReturnType<typeof vi.fn>; stop: ReturnType<typeof vi.fn> }
  let osciladores: Falso[]
  let criados: number

  beforeEach(() => {
    osciladores = []
    criados = 0
    class ContextoFalso {
      currentTime = 0
      state = "running"
      destination = {}
      constructor() {
        criados++
      }
      resume = vi.fn().mockResolvedValue(undefined)
      createOscillator() {
        const o = {
          frequency: { value: 0 },
          type: "sine",
          connect: vi.fn(),
          start: vi.fn(),
          stop: vi.fn(),
        }
        osciladores.push(o)
        return o
      }
      createGain() {
        return {
          gain: { value: 1, setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() },
          connect: vi.fn(),
        }
      }
    }
    vi.stubGlobal("AudioContext", ContextoFalso)
  })

  afterEach(() => vi.unstubAllGlobals())

  it("antes da primeira interação não toca e não cria o contexto de áudio", () => {
    const bipe = criarBipe()
    bipe.observar()
    expect(bipe.tocar()).toBe(false)
    expect(osciladores).toHaveLength(0)
    expect(criados).toBe(0)
  })

  it("depois do primeiro clique toca um bipe curto", () => {
    const bipe = criarBipe()
    const parar = bipe.observar()
    window.dispatchEvent(new Event("pointerdown"))
    expect(bipe.tocar()).toBe(true)
    expect(osciladores).toHaveLength(1)
    expect(osciladores[0].start).toHaveBeenCalled()
    expect(osciladores[0].stop).toHaveBeenCalled()
    parar()
  })

  it("o teclado também conta como interação", () => {
    const bipe = criarBipe()
    bipe.observar()
    window.dispatchEvent(new Event("keydown"))
    expect(bipe.tocar()).toBe(true)
  })

  it("navegador sem Web Audio ou que recusa: devolve false, sem erro", () => {
    vi.stubGlobal("AudioContext", undefined)
    const sem = criarBipe()
    sem.observar()
    window.dispatchEvent(new Event("pointerdown"))
    expect(() => sem.tocar()).not.toThrow()
    expect(sem.tocar()).toBe(false)

    vi.stubGlobal(
      "AudioContext",
      class {
        constructor() {
          throw new Error("recusado")
        }
      },
    )
    const recusa = criarBipe()
    recusa.observar()
    window.dispatchEvent(new Event("keydown"))
    expect(() => recusa.tocar()).not.toThrow()
    expect(recusa.tocar()).toBe(false)
  })

  it("depois de parar de observar, a interação não libera o som", () => {
    const bipe = criarBipe()
    const parar = bipe.observar()
    parar()
    window.dispatchEvent(new Event("pointerdown"))
    expect(bipe.tocar()).toBe(false)
  })
})

describe("notificação do navegador", () => {
  afterEach(() => vi.unstubAllGlobals())

  function notificacaoFalsa(permissao: NotificationPermission) {
    const criadas: { titulo: string; opcoes?: NotificationOptions }[] = []
    class Falsa {
      static permission = permissao
      static requestPermission = vi.fn().mockImplementation(async () => {
        Falsa.permission = "granted"
        return "granted" as NotificationPermission
      })
      onclick: (() => void) | null = null
      constructor(titulo: string, opcoes?: NotificationOptions) {
        criadas.push({ titulo, opcoes })
      }
      close() {}
    }
    vi.stubGlobal("Notification", Falsa)
    return { Falsa, criadas }
  }

  it("sem suporte: 'indisponivel', pedir não quebra e notificar devolve false", async () => {
    vi.stubGlobal("Notification", undefined)
    expect(permissaoDeNotificacao()).toBe("indisponivel")
    expect(await pedirPermissao()).toBe("indisponivel")
    expect(notificar("t", "c")).toBe(false)
  })

  it("só notifica com a permissão dada", () => {
    const { criadas } = notificacaoFalsa("default")
    expect(notificar("t", "c")).toBe(false)
    expect(criadas).toHaveLength(0)
  })

  it("pedir a permissão devolve a resposta e depois notifica", async () => {
    const { criadas } = notificacaoFalsa("default")
    expect(permissaoDeNotificacao()).toBe("default")
    expect(await pedirPermissao()).toBe("granted")
    expect(notificar("EquAItor", "Conversa nova para você")).toBe(true)
    expect(criadas).toEqual([{ titulo: "EquAItor", opcoes: expect.objectContaining({ body: "Conversa nova para você" }) }])
  })

  it("permissão negada: pedir devolve 'denied' sem erro", async () => {
    const { Falsa } = notificacaoFalsa("denied")
    Falsa.requestPermission.mockResolvedValue("denied")
    expect(await pedirPermissao()).toBe("denied")
    expect(notificar("t", "c")).toBe(false)
  })
})
