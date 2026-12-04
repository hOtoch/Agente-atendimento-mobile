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
from datetime import UTC, datetime, timedelta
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
    aprovar,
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


def nova_em_revisao() -> NovaVersao:
    return NovaVersao(situacao=SituacaoPerfil.EM_REVISAO, respostas=RESPOSTAS)


def nova_em_teste() -> NovaVersao:
    return NovaVersao(situacao=SituacaoPerfil.EM_TESTE, respostas=RESPOSTAS)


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
        v = await repo.criar_versao(loja_a, nova_em_teste())
        assert v.loja_id == loja_a
        assert v.situacao is SituacaoPerfil.EM_TESTE
        assert v.respostas == RESPOSTAS  # inclusive cumprimentos, despedidas, frases e rapport
        assert v.motivo_recusa is None
        assert v.teste is None
        assert v.decidido_em is None
        assert v.aprovado_em is None
        assert (v.tentativas_teste, v.conta_no_limite) == (0, True)
        assert v.criado_em is not None

    async def test_obter_devolve_a_versao_gravada(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.id == criada.id
        assert lida.numero == criada.numero
        assert lida.situacao is SituacaoPerfil.EM_TESTE
        assert lida.respostas == RESPOSTAS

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

    async def test_salvar_persiste_o_desfecho_do_teste(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        await repo.salvar(
            replace(
                criada,
                situacao=SituacaoPerfil.EM_REVISAO,
                tentativas_teste=1,
                conta_no_limite=False,
                decidido_em=AGORA,
            )
        )
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.EM_REVISAO
        assert (lida.tentativas_teste, lida.conta_no_limite, lida.decidido_em) == (1, False, AGORA)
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
        assert lida.aprovado_em == AGORA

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
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        teste = {"quebrados": [], "completo": True}
        gravou = await repo.salvar_se_situacao(
            replace(
                criada,
                situacao=SituacaoPerfil.APROVADO,
                teste=teste,
                aprovado_em=AGORA,
                decidido_em=AGORA,
            ),
            SituacaoPerfil.EM_TESTE,
        )
        assert gravou is True
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.APROVADO
        assert lida.teste == teste
        assert (lida.aprovado_em, lida.decidido_em) == (AGORA, AGORA)

    async def test_salvar_se_situacao_nao_grava_se_a_situacao_mudou(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        """Versao substituida enquanto o teste rodava: o resultado do teste e descartado."""
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        await repo.salvar(substituir(criada))
        gravou = await repo.salvar_se_situacao(
            replace(criada, situacao=SituacaoPerfil.APROVADO, aprovado_em=AGORA),
            SituacaoPerfil.EM_TESTE,
        )
        assert gravou is False
        lida = await repo.obter(criada.id)
        assert lida is not None
        assert lida.situacao is SituacaoPerfil.SUBSTITUIDO
        assert lida.aprovado_em is None

    async def test_salvar_se_situacao_de_versao_inexistente_devolve_false(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        fantasma = replace(criada, id=uuid4())
        assert await repo.salvar_se_situacao(fantasma, SituacaoPerfil.EM_TESTE) is False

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
        em_teste = await repo.criar_versao(loja_a, nova_em_teste())
        aprovada = await repo.criar_versao(loja_a, nova_em_revisao())
        await repo.salvar(aprovar(aprovada, AGORA))
        pendente = await repo.criar_versao(loja_b, nova_em_revisao())
        ids = {v.id for _, v in await repo.em_revisao()}
        assert pendente.id in ids
        assert em_teste.id not in ids
        assert aprovada.id not in ids

    # --- em_teste_desde --------------------------------------------------------------------

    async def test_em_teste_desde_pega_so_o_em_teste_parado(
        self, repo: RepositorioPerfis, loja_a: UUID, loja_b: UUID
    ) -> None:
        parada = await repo.criar_versao(loja_a, nova_em_teste())
        await repo.criar_versao(loja_a, nova_em_revisao())  # nao esta em teste
        na_outra = await repo.criar_versao(loja_b, nova_em_teste())
        futuro = parada.criado_em + timedelta(hours=1)
        achadas = await repo.em_teste_desde(futuro)
        assert {(loja, v.id) for loja, v in achadas} == {(loja_a, parada.id), (loja_b, na_outra.id)}
        assert await repo.em_teste_desde(parada.criado_em - timedelta(hours=1)) == []

    async def test_em_teste_desde_conta_a_partir_da_ultima_tentativa(
        self, repo: RepositorioPerfis, loja_a: UUID
    ) -> None:
        """A repeticao grava `decidido_em`: o tempo parado conta dali, nao da criacao."""
        criada = await repo.criar_versao(loja_a, nova_em_teste())
        ultima = criada.criado_em + timedelta(minutes=50)
        await repo.salvar(replace(criada, tentativas_teste=1, decidido_em=ultima))
        assert await repo.em_teste_desde(criada.criado_em + timedelta(minutes=60)) != []
        assert await repo.em_teste_desde(criada.criado_em + timedelta(minutes=40)) == []
        assert await repo.em_teste_desde(ultima) == []  # estritamente anterior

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
