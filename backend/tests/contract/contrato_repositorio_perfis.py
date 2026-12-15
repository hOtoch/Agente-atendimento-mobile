"""Suite de contrato REUTILIZAVEL da `RepositorioPerfis`.

Todo repositorio de perfis (memoria, SQL) deve passar nesta mesma suite. Como reutilizar:

1. Crie `tests/contract/test_<adaptador>.py` (ou `tests/integration/...` se precisar de banco).
2. Importe `ContratoRepositorioPerfis` e crie uma subclasse cujo nome comece com `Test`
   (a base nao e coletada pelo pytest, so as subclasses `Test*`).
3. Sobrescreva a fixture `repo` (pode ser async, com `yield`). Se o adaptador exigir que a
   loja exista (chave estrangeira), sobrescreva tambem `loja_a` e `loja_b` para criar as lojas.

    class TestRepositorioPerfisMemoria(ContratoRepositorioPerfis):
        @pytest.fixture
        def repo(self) -> RepositorioPerfis:
            return RepositorioPerfisEmMemoria()

Fixtures extras do contrato (a base entrega o padrao em memoria):

- `usuario`: o id de quem envia (o SQL cria o login, por causa da chave estrangeira);
- `mensagem`: `async (versao_id | None) -> UUID` cria uma mensagem que saiu com essa versao.

Os casos usam apenas a API publica da porta.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.perfil_atendimento.portas import MensagemNaoEncontrada, RepositorioPerfis
from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
    Diferencial,
    NovaVersao,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    recusar,
    substituir,
)

AGORA = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)

RESPOSTAS = RespostasAtendimento(
    tom=TomPartida.DESCONTRAIDO,
    emoji=UsoEmoji.POUCOS,
    ritmo=Ritmo.CONSULTIVO,
    diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA, Diferencial.ENTREGA_MESMO_DIA}),
    diferenciais_extras=("Atendimento aos sábados",),
    expressoes=("show", "tamo junto"),
    cumprimentos=("Opa, tudo certo?", "Fala, beleza?"),
    despedidas=("Qualquer coisa chama aqui",),
    frases=("Esse aqui tá saindo muito",),
    rapport=False,
)


def nova(situacao: SituacaoPerfil = SituacaoPerfil.APROVADO, **extra: object) -> NovaVersao:
    base = NovaVersao(
        respostas=RESPOSTAS,
        situacao=situacao,
        aprovado_em=AGORA if situacao is SituacaoPerfil.APROVADO else None,
    )
    return replace(base, **extra)  # type: ignore[arg-type]


Mensagens = Callable[[UUID | None], Awaitable[UUID]]


class ContratoRepositorioPerfis:
    """Casos do contrato; a subclasse `Test*` entrega a fixture `repo`."""

    @pytest.fixture
    def loja_a(self) -> UUID:
        return uuid4()

    @pytest.fixture
    def loja_b(self) -> UUID:
        return uuid4()

    @pytest.fixture
    def usuario(self) -> UUID:
        return uuid4()

    # --- criar_versao / obter --------------------------------------------------------------

    async def test_criar_versao_numera_1_2_3(self, repo: RepositorioPerfis, loja_a: UUID) -> None:
        v1 = await repo.criar_versao(loja_a, nova())
        v2 = await repo.criar_versao(loja_a, nova())
        v3 = await repo.criar_versao(loja_a, nova())
        assert [v1.numero, v2.numero, v3.numero] == [1, 2, 3]

    async def test_numeracao_e_por_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.criar_versao(loja_a, nova())
        await repo.criar_versao(loja_a, nova())
        b1 = await repo.criar_versao(loja_b, nova())
        assert b1.numero == 1

    async def test_criar_versao_devolve_os_campos_informados(
        self, repo: RepositorioPerfis, loja_a: UUID, usuario: UUID
    ) -> None:
        v = await repo.criar_versao(
            loja_a,
            nova(enviado_por=usuario, aceite_em=AGORA, aceite_texto=TEXTO_ACEITE),
        )
        assert v.loja_id == loja_a
        assert v.situacao is SituacaoPerfil.APROVADO
        assert v.respostas == RESPOSTAS  # inclusive cumprimentos, despedidas, frases e rapport
        assert v.motivo_recusa is None
        assert v.aprovado_em == AGORA and v.decidido_em == AGORA
        assert (v.enviado_por, v.aceite_em, v.aceite_texto) == (usuario, AGORA, TEXTO_ACEITE)
        assert v.criado_em is not None

    async def test_versao_sem_aceite_le_com_campos_vazios(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        """Versao anterior a regra do aceite: sem quem enviou, sem data e sem texto."""
        v = await repo.criar_versao(loja_a, nova())
        assert (v.enviado_por, v.aceite_em, v.aceite_texto, v.enviado_por_email) == (
            None,
            None,
            None,
            None,
        )

    async def test_obter_devolve_a_versao_gravada(
        self, repo: RepositorioPerfis, loja_a: UUID, usuario: UUID
    ) -> None:
        criada = await repo.criar_versao(
            loja_a, nova(enviado_por=usuario, aceite_em=AGORA, aceite_texto=TEXTO_ACEITE)
        )
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.id == criada.id
        assert lida.numero == criada.numero
        assert lida.situacao is SituacaoPerfil.APROVADO
        assert lida.respostas == RESPOSTAS
        assert (lida.enviado_por, lida.aceite_em, lida.aceite_texto) == (
            usuario,
            AGORA,
            TEXTO_ACEITE,
        )
        assert lida.enviado_por_email is not None  # o login de quem enviou vem junto

    async def test_obter_inexistente_devolve_none(self, repo: RepositorioPerfis) -> None:
        assert await repo.obter(uuid4()) is None

    # --- versoes ---------------------------------------------------------------------------

    async def test_versoes_mais_recente_primeiro(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        for _ in range(3):
            await repo.criar_versao(loja_a, nova())
        versoes = await repo.versoes(loja_a)
        assert [v.numero for v in versoes] == [3, 2, 1]

    async def test_versoes_so_da_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.criar_versao(loja_a, nova())
        await repo.criar_versao(loja_b, nova())
        assert [v.loja_id for v in await repo.versoes(loja_a)] == [loja_a]

    async def test_versoes_de_loja_sem_perfil_e_lista_vazia(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        assert await repo.versoes(loja_a) == []

    # --- salvar ----------------------------------------------------------------------------

    async def test_salvar_persiste_a_recusa_com_motivo_e_data(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova())
        await repo.salvar(recusar(criada, "frases pouco naturais", AGORA))
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.RECUSADO
        assert lida.motivo_recusa == "frases pouco naturais"
        assert lida.decidido_em == AGORA
        assert lida.aprovado_em == AGORA  # o historico de quando valeu

    async def test_salvar_persiste_a_substituicao(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova())
        await repo.salvar(substituir(criada))
        lida = await repo.obter(criada.id)
        assert lida is not None and lida.situacao is SituacaoPerfil.SUBSTITUIDO

    async def test_salvar_nao_reescreve_respostas_nem_aceite(
        self, repo: RepositorioPerfis, loja_a: UUID, usuario: UUID
    ) -> None:
        criada = await repo.criar_versao(
            loja_a, nova(enviado_por=usuario, aceite_em=AGORA, aceite_texto=TEXTO_ACEITE)
        )
        outras = replace(RESPOSTAS, tom=TomPartida.FORMAL)
        await repo.salvar(
            replace(
                criada, respostas=outras, aceite_texto="outro", aceite_em=None, enviado_por=None
            )
        )
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.respostas == RESPOSTAS
        assert (lida.enviado_por, lida.aceite_em, lida.aceite_texto) == (
            usuario,
            AGORA,
            TEXTO_ACEITE,
        )

    async def test_salvar_nao_mexe_nas_outras_versoes(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        v1 = await repo.criar_versao(loja_a, nova())
        v2 = await repo.criar_versao(loja_a, nova())
        await repo.salvar(substituir(v2))
        lida = await repo.obter(v1.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.APROVADO

    # --- travar_loja -----------------------------------------------------------------------

    async def test_travar_loja_nao_altera_as_versoes(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova())
        await repo.travar_loja(loja_a)
        assert await repo.versoes(loja_a) == [criada]

    # --- em_uso ----------------------------------------------------------------------------

    async def test_em_uso_traz_a_aprovada_mais_recente_de_cada_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        v1 = await repo.criar_versao(loja_a, nova())
        await repo.salvar(substituir(v1))
        v2 = await repo.criar_versao(loja_a, nova())
        vb = await repo.criar_versao(loja_b, nova())
        achadas = await repo.em_uso()
        assert {(loja, v.id) for loja, v in achadas} == {(loja_a, v2.id), (loja_b, vb.id)}

    async def test_em_uso_ignora_recusada_e_substituida(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        derrubada = await repo.criar_versao(loja_a, nova())
        await repo.salvar(recusar(derrubada, "ruim", AGORA))
        antiga = await repo.criar_versao(loja_b, nova())
        await repo.salvar(substituir(antiga))
        assert await repo.em_uso() == []

    # --- da_mensagem -----------------------------------------------------------------------

    async def test_da_mensagem_devolve_a_versao_que_valia(
        self, repo: RepositorioPerfis, loja_a: UUID, mensagem: Mensagens
    ) -> None:
        versao = await repo.criar_versao(loja_a, nova())
        achada = await repo.da_mensagem(await mensagem(versao.id))
        assert achada is not None
        assert achada.id == versao.id and achada.respostas == RESPOSTAS

    async def test_da_mensagem_sem_perfil_e_none(
        self, repo: RepositorioPerfis, mensagem: Mensagens
    ) -> None:
        assert await repo.da_mensagem(await mensagem(None)) is None

    async def test_da_mensagem_inexistente_levanta(self, repo: RepositorioPerfis) -> None:
        with pytest.raises(MensagemNaoEncontrada):
            await repo.da_mensagem(uuid4())

    # --- ativo -----------------------------------------------------------------------------

    async def test_ativo_padrao_e_true(self, repo: RepositorioPerfis, loja_a: UUID) -> None:
        assert await repo.ativo(loja_a) is True

    async def test_definir_ativo_liga_e_desliga(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        await repo.definir_ativo(loja_a, False)
        assert await repo.ativo(loja_a) is False
        await repo.definir_ativo(loja_a, True)
        assert await repo.ativo(loja_a) is True

    async def test_ativo_e_por_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.definir_ativo(loja_a, False)
        assert await repo.ativo(loja_b) is True
