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

Os casos usam apenas a API publica da porta.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.perfil_atendimento.portas import RepositorioPerfis
from app.domain.perfil_atendimento import (
    Diferencial,
    NovaVersao,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    VozExtraida,
    aprovar,
    concluir_leitura,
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
)

CONVERSAS = (
    (("cliente", "oi, tem iphone?"), ("loja", "Tem sim! Qual você prefere?")),
    (("cliente", "bom dia"), ("loja", "Bom dia! Em que posso ajudar?")),
)


def nova_em_revisao(**mudancas: object) -> NovaVersao:
    return replace(
        NovaVersao(situacao=SituacaoPerfil.EM_REVISAO, respostas=RESPOSTAS),
        **mudancas,  # type: ignore[arg-type]
    )


def nova_em_leitura() -> NovaVersao:
    return NovaVersao(situacao=SituacaoPerfil.EM_LEITURA, respostas=RESPOSTAS, conversas=CONVERSAS)


class ContratoRepositorioPerfis:
    """Casos do contrato; a subclasse `Test*` entrega a fixture `repo`."""

    @pytest.fixture
    def loja_a(self) -> UUID:
        return uuid4()

    @pytest.fixture
    def loja_b(self) -> UUID:
        return uuid4()

    # --- criar_versao / obter --------------------------------------------------------------

    async def test_criar_versao_numera_1_2_3(self, repo: RepositorioPerfis, loja_a: UUID) -> None:
        v1 = await repo.criar_versao(loja_a, nova_em_revisao())
        v2 = await repo.criar_versao(loja_a, nova_em_revisao())
        v3 = await repo.criar_versao(loja_a, nova_em_revisao())
        assert [v1.numero, v2.numero, v3.numero] == [1, 2, 3]

    async def test_numeracao_e_por_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.criar_versao(loja_a, nova_em_revisao())
        b1 = await repo.criar_versao(loja_b, nova_em_revisao())
        assert b1.numero == 1

    async def test_criar_versao_devolve_os_campos_informados(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        voz = VozExtraida(
            cumprimento="Fala!", expressoes=("bora",), tom_observado=TomPartida.NEUTRO
        )
        nova = nova_em_revisao(voz=voz, divergencias=("Tom: x",))
        v = await repo.criar_versao(loja_a, nova)
        assert v.loja_id == loja_a
        assert v.situacao is SituacaoPerfil.EM_REVISAO
        assert v.respostas == RESPOSTAS
        assert v.voz == voz
        assert v.divergencias == ("Tom: x",)
        assert v.conversas is None
        assert v.motivo_recusa is None
        assert v.teste is None
        assert v.decidido_em is None
        assert v.criado_em is not None

    async def test_obter_devolve_a_versao_gravada(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.id == criada.id
        assert lida.numero == criada.numero
        assert lida.situacao is SituacaoPerfil.EM_LEITURA
        assert lida.respostas == RESPOSTAS
        assert lida.voz is None

    async def test_conversas_voltam_como_tuplas(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.conversas == CONVERSAS

    async def test_obter_inexistente_devolve_none(self, repo: RepositorioPerfis) -> None:
        assert await repo.obter(uuid4()) is None

    # --- versoes ---------------------------------------------------------------------------

    async def test_versoes_mais_recente_primeiro(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        for _ in range(3):
            await repo.criar_versao(loja_a, nova_em_revisao())
        versoes = await repo.versoes(loja_a)
        assert [v.numero for v in versoes] == [3, 2, 1]

    async def test_versoes_so_da_loja(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.criar_versao(loja_b, nova_em_revisao())
        assert [v.loja_id for v in await repo.versoes(loja_a)] == [loja_a]

    async def test_versoes_de_loja_sem_perfil_e_lista_vazia(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        assert await repo.versoes(loja_a) == []

    # --- salvar ----------------------------------------------------------------------------

    async def test_salvar_persiste_situacao_voz_e_apaga_conversas(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        voz = VozExtraida(
            cumprimento="Oi, tudo bem?",
            despedida="Qualquer coisa é só chamar",
            expressoes=("bora",),
            frases_exemplo=("show, já separo pra você",),
            tom_observado=TomPartida.FORMAL,
            emoji_observado=UsoEmoji.NENHUM,
        )
        await repo.salvar(concluir_leitura(criada, voz, ("Tom: x",)))
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.EM_REVISAO
        assert lida.voz == voz
        assert lida.divergencias == ("Tom: x",)
        assert lida.conversas is None
        assert lida.numero == criada.numero

    async def test_salvar_persiste_aprovacao_e_data(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.salvar(aprovar(criada, AGORA))
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.APROVADO
        assert lida.decidido_em == AGORA

    async def test_salvar_persiste_recusa_com_motivo(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.salvar(recusar(criada, "frases pouco naturais", AGORA))
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.RECUSADO
        assert lida.motivo_recusa == "frases pouco naturais"

    async def test_salvar_persiste_o_resultado_do_teste(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_revisao())
        teste = {"custo_us": 0.07, "quebrados": [], "casos": {"giria": "ok"}}
        await repo.salvar(replace(criada, teste=teste))
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.teste == teste

    async def test_salvar_nao_mexe_nas_outras_versoes(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        v1 = await repo.criar_versao(loja_a, nova_em_revisao())
        v2 = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.salvar(aprovar(v2, AGORA))
        lida = await repo.obter(v1.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.EM_REVISAO

    # --- salvar_se_situacao ----------------------------------------------------------------

    async def test_salvar_se_situacao_grava_quando_a_situacao_confere(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        voz = VozExtraida(cumprimento="Fala!")
        gravou = await repo.salvar_se_situacao(
            concluir_leitura(criada, voz, ()), SituacaoPerfil.EM_LEITURA
        )
        assert gravou is True
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.EM_REVISAO
        assert lida.voz == voz
        assert lida.conversas is None

    async def test_salvar_se_situacao_nao_grava_se_a_situacao_mudou(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        """Versao substituida enquanto a leitura rodava: o resultado da leitura e descartado."""
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        await repo.salvar(substituir(criada))
        gravou = await repo.salvar_se_situacao(
            concluir_leitura(criada, VozExtraida(cumprimento="Fala!"), ()),
            SituacaoPerfil.EM_LEITURA,
        )
        assert gravou is False
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.SUBSTITUIDO
        assert lida.voz is None
        assert lida.conversas is None

    async def test_salvar_se_situacao_de_versao_inexistente_devolve_false(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_leitura())
        fantasma = replace(criada, id=uuid4())
        assert await repo.salvar_se_situacao(fantasma, SituacaoPerfil.EM_LEITURA) is False

    # --- travar_loja -----------------------------------------------------------------------

    async def test_travar_loja_nao_altera_as_versoes(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.travar_loja(loja_a)
        assert await repo.versoes(loja_a) == [criada]

    # --- em_revisao ------------------------------------------------------------------------

    async def test_em_revisao_lista_de_todas_as_lojas(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        va = await repo.criar_versao(loja_a, nova_em_revisao())
        vb = await repo.criar_versao(loja_b, nova_em_revisao())
        achadas = await repo.em_revisao()
        assert {(loja, v.id) for loja, v in achadas} == {(loja_a, va.id), (loja_b, vb.id)}

    async def test_em_revisao_ignora_as_outras_situacoes(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        em_leitura = await repo.criar_versao(loja_a, nova_em_leitura())
        aprovada = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.salvar(aprovar(aprovada, AGORA))
        pendente = await repo.criar_versao(loja_b, nova_em_revisao())
        ids = {v.id for _, v in await repo.em_revisao()}
        assert pendente.id in ids
        assert em_leitura.id not in ids
        assert aprovada.id not in ids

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
