"""Implementacoes em memoria das portas de autenticacao (testes unitarios; sem IO)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from uuid import UUID, uuid4

from app.application.auth.modelos import (
    Acesso,
    ChaveLimite,
    DadosSessao,
    ResultadoVerificacao,
    Usuario,
    VendedorParaAcesso,
    normalizar_email,
)
from app.domain.acesso import Papel
from app.domain.onboarding import SituacaoAgente


class SenhaSemHash:
    """Hasher de mentira (`hash:<senha>`): so para testes."""

    async def gerar(self, senha: str) -> str:
        return f"hash:{senha}"

    async def conferir(self, senha: str, hash_: str) -> bool:
        return hash_ == f"hash:{senha}"


class MemoriaUsuarios:
    def __init__(self) -> None:
        self.por_id: dict[UUID, Usuario] = {}
        self.lojas: dict[UUID, str] = {}
        self.situacoes: dict[UUID, SituacaoAgente] = {}
        self.logins: list[UUID] = []

    def adicionar_loja(self, loja_id: UUID, nome: str) -> None:
        self.lojas[loja_id] = nome

    def definir_situacao(self, loja_id: UUID, situacao: SituacaoAgente) -> None:
        """Muda a situacao do agente da loja (vale para todos os usuarios dela)."""
        self.situacoes[loja_id] = situacao

    def _situacao(self, loja_id: UUID) -> SituacaoAgente:
        return self.situacoes.get(loja_id, SituacaoAgente.LIBERADO)

    def _com_situacao(self, usuario: Usuario | None) -> Usuario | None:
        if usuario is None or usuario.loja_id is None:
            return usuario
        return replace(usuario, situacao_agente=self._situacao(usuario.loja_id))

    def adicionar(
        self,
        loja_id: UUID,
        email: str,
        senha_hash: str,
        *,
        senha_provisoria: bool = False,
        papel: Papel = Papel.GERENTE,
        vendedor_id: UUID | None = None,
        nome: str | None = None,
    ) -> Usuario:
        usuario = Usuario(
            id=uuid4(),
            loja_id=loja_id,
            loja_nome=self.lojas.get(loja_id, "Loja"),
            email=normalizar_email(email),
            senha_hash=senha_hash,
            senha_provisoria=senha_provisoria,
            ativo=True,
            situacao_agente=self._situacao(loja_id),
            papel=papel,
            vendedor_id=vendedor_id,
            nome=nome,
        )
        self.por_id[usuario.id] = usuario
        return usuario

    def desativar(self, usuario_id: UUID) -> None:
        self.por_id[usuario_id] = replace(self.por_id[usuario_id], ativo=False)

    async def obter_por_email(self, email: str) -> Usuario | None:
        return self._com_situacao(next((u for u in self.por_id.values() if u.email == email), None))

    async def obter_por_id(self, usuario_id: UUID) -> Usuario | None:
        return self._com_situacao(self.por_id.get(usuario_id))

    async def criar(
        self,
        loja_id: UUID,
        email: str,
        senha_hash: str,
        *,
        senha_provisoria: bool,
        papel: Papel = Papel.GERENTE,
        vendedor_id: UUID | None = None,
        nome: str | None = None,
    ) -> Usuario:
        return self.adicionar(
            loja_id,
            email,
            senha_hash,
            senha_provisoria=senha_provisoria,
            papel=papel,
            vendedor_id=vendedor_id,
            nome=nome,
        )

    async def atualizar_senha(
        self, usuario_id: UUID, senha_hash: str, *, senha_provisoria: bool
    ) -> None:
        self.por_id[usuario_id] = replace(
            self.por_id[usuario_id], senha_hash=senha_hash, senha_provisoria=senha_provisoria
        )

    async def registrar_login(self, usuario_id: UUID, quando: datetime) -> None:
        self.logins.append(usuario_id)
        self.por_id[usuario_id] = replace(self.por_id[usuario_id], ultimo_login_em=quando)

    async def criar_admin(self, email: str, senha_hash: str) -> Usuario:
        usuario = Usuario(
            id=uuid4(),
            loja_id=None,
            loja_nome=None,
            email=normalizar_email(email),
            senha_hash=senha_hash,
            senha_provisoria=True,
            ativo=True,
            situacao_agente=None,
            admin=True,
        )
        self.por_id[usuario.id] = usuario
        return usuario

    async def listar_admins(self) -> list[Usuario]:
        return sorted((u for u in self.por_id.values() if u.admin), key=lambda u: u.email)

    async def definir_ativo(self, usuario_id: UUID, ativo: bool) -> None:
        self.por_id[usuario_id] = replace(self.por_id[usuario_id], ativo=ativo)


class MemoriaAcessos:
    """Gestao de acessos em memoria, sobre os mesmos usuarios do `MemoriaUsuarios`."""

    def __init__(self, usuarios: MemoriaUsuarios) -> None:
        self._u = usuarios
        self.vendedores: dict[UUID, tuple[UUID, str, bool]] = {}  # id -> (loja, nome, ativo)

    def adicionar_vendedor(self, loja_id: UUID, nome: str, *, ativo: bool = True) -> UUID:
        vendedor_id = uuid4()
        self.vendedores[vendedor_id] = (loja_id, nome, ativo)
        return vendedor_id

    def _acesso(self, u: Usuario) -> Acesso:
        assert u.papel is not None
        vendedor = self.vendedores.get(u.vendedor_id) if u.vendedor_id else None
        return Acesso(
            usuario_id=u.id,
            email=u.email,
            papel=u.papel,
            nome=u.nome,
            vendedor_id=u.vendedor_id,
            vendedor_nome=None if vendedor is None else vendedor[1],
            ativo=u.ativo,
            ultimo_login_em=u.ultimo_login_em,
        )

    def _da_loja(self, loja_id: UUID) -> list[Usuario]:
        return [u for u in self._u.por_id.values() if u.loja_id == loja_id and not u.admin]

    async def listar(self, loja_id: UUID) -> list[Acesso]:
        return [self._acesso(u) for u in sorted(self._da_loja(loja_id), key=lambda u: u.email)]

    async def obter(self, loja_id: UUID, usuario_id: UUID) -> Acesso | None:
        achado = next((u for u in self._da_loja(loja_id) if u.id == usuario_id), None)
        return None if achado is None else self._acesso(achado)

    async def vendedor(self, loja_id: UUID, vendedor_id: UUID) -> VendedorParaAcesso | None:
        achado = self.vendedores.get(vendedor_id)
        if achado is None or achado[0] != loja_id:
            return None
        com_login = any(u.ativo and u.vendedor_id == vendedor_id for u in self._da_loja(loja_id))
        return VendedorParaAcesso(vendedor_id, achado[1], achado[2], com_login)

    async def gerentes_ativos(self, loja_id: UUID) -> list[UUID]:
        return [u.id for u in self._da_loja(loja_id) if u.ativo and u.papel is Papel.GERENTE]

    async def liberar_vendedor(self, vendedor_id: UUID, *, exceto: UUID | None) -> None:
        for u in list(self._u.por_id.values()):
            if u.vendedor_id == vendedor_id and not u.ativo and u.id != exceto:
                self._u.por_id[u.id] = replace(u, vendedor_id=None)

    async def reativar(
        self,
        usuario_id: UUID,
        *,
        senha_hash: str,
        papel: Papel,
        vendedor_id: UUID | None,
        nome: str | None,
    ) -> None:
        self._u.por_id[usuario_id] = replace(
            self._u.por_id[usuario_id],
            ativo=True,
            senha_hash=senha_hash,
            senha_provisoria=True,
            papel=papel,
            vendedor_id=vendedor_id,
            nome=nome,
        )

    async def desativar_de_vendedores(
        self, loja_id: UUID, vendedor_ids: Sequence[UUID]
    ) -> list[UUID]:
        alvo = [
            u.id
            for u in self._da_loja(loja_id)
            if u.ativo and u.papel is Papel.VENDEDOR and u.vendedor_id in set(vendedor_ids)
        ]
        for usuario_id in alvo:
            self._u.por_id[usuario_id] = replace(self._u.por_id[usuario_id], ativo=False)
        return alvo


class MemoriaSessoes:
    def __init__(self) -> None:
        self._dados: dict[str, DadosSessao] = {}
        self.renovacoes: list[str] = []

    def ativos(self) -> int:
        return len(self._dados)

    async def criar(
        self,
        usuario_id: UUID,
        loja_id: UUID | None,
        papel: Papel | None = None,
        vendedor_id: UUID | None = None,
    ) -> str:
        token = f"token-{uuid4().hex}"
        self._dados[token] = DadosSessao(usuario_id, loja_id, papel, vendedor_id)
        return token

    async def obter(self, token: str) -> DadosSessao | None:
        return self._dados.get(token)

    async def renovar(self, token: str) -> bool:
        self.renovacoes.append(token)
        return token in self._dados

    async def encerrar(self, token: str) -> None:
        self._dados.pop(token, None)

    async def encerrar_do_usuario(self, usuario_id: UUID, *, manter: str | None = None) -> None:
        for token in [t for t, d in self._dados.items() if d.usuario_id == usuario_id]:
            if token != manter:
                del self._dados[token]


class LimiteTentativasMemoria:
    """Contador de falhas em memoria (janela fixa a partir da primeira falha)."""

    def __init__(self, janela_s: int, relogio: Callable[[], float] = time.monotonic) -> None:
        self._janela = janela_s
        self._relogio = relogio
        self._falhas: dict[str, tuple[int, float]] = {}  # chave -> (contagem, expira_em)

    def _contagem(self, chave: str) -> tuple[int, float]:
        contagem, expira = self._falhas.get(chave, (0, 0.0))
        if contagem and expira <= self._relogio():
            del self._falhas[chave]
            return 0, 0.0
        return contagem, expira

    async def bloqueado(self, chaves: Sequence[ChaveLimite]) -> int | None:
        restantes = []
        for c in chaves:
            contagem, expira = self._contagem(c.chave)
            if contagem >= c.max_falhas:
                restantes.append(max(1, round(expira - self._relogio())))
        return max(restantes) if restantes else None

    async def registrar_falha(self, chaves: Sequence[ChaveLimite]) -> None:
        for c in chaves:
            contagem, expira = self._contagem(c.chave)
            if not contagem:
                expira = self._relogio() + self._janela
            self._falhas[c.chave] = (contagem + 1, expira)

    async def limpar(self, chaves: Sequence[ChaveLimite]) -> None:
        for c in chaves:
            self._falhas.pop(c.chave, None)


class VerificadorHumanoMemoria:
    """Verificador de mentira: devolve sempre o resultado combinado e guarda as chamadas."""

    def __init__(self, resultado: ResultadoVerificacao = ResultadoVerificacao.APROVADO) -> None:
        self.resultado = resultado
        self.chamadas: list[tuple[str | None, str | None]] = []

    async def verificar(self, token: str | None, ip: str | None) -> ResultadoVerificacao:
        self.chamadas.append((token, ip))
        return self.resultado
