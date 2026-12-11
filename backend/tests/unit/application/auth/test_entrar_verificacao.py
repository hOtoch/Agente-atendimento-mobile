"""Login com verificacao de humano (Turnstile): ordem limite -> verificador -> senha."""

import logging
from uuid import uuid4

import pytest

from app.application.auth.casos_de_uso import Entrar
from app.application.auth.memoria import (
    LimiteTentativasMemoria,
    MemoriaSessoes,
    MemoriaUsuarios,
    SenhaSemHash,
    VerificadorHumanoMemoria,
)
from app.application.auth.modelos import (
    ChaveLimite,
    MuitasTentativas,
    ResultadoVerificacao,
    VerificacaoHumanaFalhou,
)

SENHA = "senha-segura-123"


class HasherContado(SenhaSemHash):
    def __init__(self) -> None:
        self.conferencias = 0

    async def conferir(self, senha: str, hash_: str) -> bool:
        self.conferencias += 1
        return await super().conferir(senha, hash_)


async def _montar(
    resultado: ResultadoVerificacao | None,
) -> tuple[Entrar, HasherContado, LimiteTentativasMemoria, VerificadorHumanoMemoria | None]:
    usuarios, sessoes, hasher = MemoriaUsuarios(), MemoriaSessoes(), HasherContado()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja")
    usuarios.adicionar(loja, "dono@loja.com", await hasher.gerar(SENHA))
    hasher.conferencias = 0
    limite = LimiteTentativasMemoria(janela_s=900)
    verificador = VerificadorHumanoMemoria(resultado) if resultado is not None else None
    entrar = Entrar(
        usuarios, hasher, sessoes, limite=limite, verificador=verificador, max_falhas_email=2
    )
    return entrar, hasher, limite, verificador


async def test_aprovado_entra() -> None:
    entrar, _, _, verificador = await _montar(ResultadoVerificacao.APROVADO)
    r = await entrar("dono@loja.com", SENHA, ip="1.2.3.4", token_humano="tok")
    assert r.identidade.email == "dono@loja.com"
    assert verificador is not None and verificador.chamadas == [("tok", "1.2.3.4")]


async def test_recusado_nao_confere_senha_e_registra_falha() -> None:
    entrar, hasher, limite, _ = await _montar(ResultadoVerificacao.RECUSADO)
    with pytest.raises(VerificacaoHumanaFalhou):
        await entrar("dono@loja.com", SENHA, ip="1.2.3.4", token_humano="ruim")
    assert hasher.conferencias == 0
    # a falha entrou nas chaves de e-mail e de IP: 1 falha de 2 tolerados ainda nao bloqueia...
    assert await limite.bloqueado([_chave("email:dono@loja.com", 2)]) is None
    await limite.registrar_falha([_chave("email:dono@loja.com", 2)])
    assert await limite.bloqueado([_chave("email:dono@loja.com", 2)]) is not None
    assert await limite.bloqueado([_chave("ip:1.2.3.4", 1)]) is not None


async def test_recusado_repetido_acaba_bloqueando() -> None:
    entrar, hasher, _, _ = await _montar(ResultadoVerificacao.RECUSADO)
    for _ in range(2):
        with pytest.raises(VerificacaoHumanaFalhou):
            await entrar("dono@loja.com", SENHA, token_humano=None)
    with pytest.raises(MuitasTentativas):
        await entrar("dono@loja.com", SENHA, token_humano=None)
    assert hasher.conferencias == 0


async def test_bloqueado_vem_antes_do_verificador() -> None:
    entrar, _, limite, verificador = await _montar(ResultadoVerificacao.APROVADO)
    await limite.registrar_falha([_chave("email:dono@loja.com", 2)] * 2)
    with pytest.raises(MuitasTentativas):
        await entrar("dono@loja.com", SENHA, token_humano="tok")
    assert verificador is not None and verificador.chamadas == []


async def test_indisponivel_segue_e_loga(caplog: pytest.LogCaptureFixture) -> None:
    entrar, _, _, _ = await _montar(ResultadoVerificacao.INDISPONIVEL)
    with caplog.at_level(logging.WARNING):
        r = await entrar("dono@loja.com", SENHA, ip="1.2.3.4", token_humano="tok")
    assert r.token
    assert any("turnstile_indisponivel" in m.getMessage() for m in caplog.records)


async def test_sem_verificador_comportamento_de_hoje() -> None:
    entrar, _, _, _ = await _montar(None)
    r = await entrar("dono@loja.com", SENHA)
    assert r.identidade.email == "dono@loja.com"


def _chave(chave: str, maximo: int) -> ChaveLimite:
    return ChaveLimite(chave, maximo)
