import { Button } from "@/components/ui/button"

/** Rodapé das abas: Voltar (desabilitado na primeira aba) e o botão que segue para a próxima. */
export function RodapeAba({
  aoVoltar,
  aoContinuar,
  rotuloContinuar = "Continuar",
  salvando = false,
  continuarDesabilitado = false,
}: {
  aoVoltar?: () => void
  aoContinuar?: () => void
  rotuloContinuar?: string
  salvando?: boolean
  continuarDesabilitado?: boolean
}) {
  return (
    <div className="flex items-center justify-between gap-2 border-t pt-4">
      <Button type="button" variant="outline" onClick={aoVoltar} disabled={!aoVoltar || salvando}>
        Voltar
      </Button>
      {aoContinuar ? (
        <Button type="button" onClick={aoContinuar} disabled={salvando || continuarDesabilitado}>
          {salvando ? "Salvando…" : rotuloContinuar}
        </Button>
      ) : null}
    </div>
  )
}
