"""A foto sai antes do texto da rodada (ordem garantida pelo codigo, canal fake)."""

from __future__ import annotations

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.canal import TipoMensagem
from app.application.fotos import RepositorioFotosEmMemoria
from tests.unit.application.agente.apoio_processar import chamada, criar_cenario, texto

SKU = "IP16-128-PRETO"


async def test_imagem_sai_antes_do_texto_mesmo_se_o_llm_escreveu_antes() -> None:
    repo = RepositorioFotosEmMemoria()
    c = await criar_cenario(
        [
            # o modelo "fala" junto da chamada: esse texto nunca sai antes da foto
            RespostaRoteirizada(
                texto="Excelente escolha!",
                chamadas=[chamada("t1", "confirmar_item", {"sku": SKU})],
            ),
            RespostaRoteirizada(chamadas=[chamada("t2", "enviar_foto", {"sku": SKU})]),
            texto("Ótima escolha, o preto é lindo. Quer ver o valor?"),
        ],
        fotos=repo,
    )
    await repo.adicionar(
        c.loja_id, modelo="iPhone 16", cor=None, sku=None, midia_url="http://x/foto.jpg", ordem=0
    )

    await c.turno("quero o iphone 16 preto de 128")

    tipos = [m.tipo for m in c.canal.enviadas]
    assert tipos == [TipoMensagem.IMAGEM, TipoMensagem.TEXTO]
    assert c.canal.enviadas[0].midia_url == "http://x/foto.jpg"
    assert c.canal.enviadas[1].texto == "Ótima escolha, o preto é lindo. Quer ver o valor?"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.fotos_enviadas == (SKU,)


async def test_sem_foto_so_o_texto_sai() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "confirmar_item", {"sku": SKU})]),
            RespostaRoteirizada(chamadas=[chamada("t2", "enviar_foto", {"sku": SKU})]),
            texto("Ótima escolha. Quer ver o valor?"),
        ],
        fotos=RepositorioFotosEmMemoria(),
    )

    await c.turno("quero o iphone 16 preto de 128")

    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]
