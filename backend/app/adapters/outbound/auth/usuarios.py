"""Repositorio SQL de usuarios (o admin geral nao tem loja: join externo com `lojas`)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Loja, UsuarioRow
from app.application.auth.modelos import Usuario, normalizar_email
from app.domain.acesso import Papel
from app.domain.onboarding import SituacaoAgente


def _papel_de(row: UsuarioRow) -> Papel | None:
    """Admin geral nao tem papel; login de loja sem papel (criado pelo codigo antigo) e gerente."""
    if row.admin:
        return None
    return Papel.GERENTE if row.papel is None else Papel(row.papel)


def _para_usuario(row: UsuarioRow, loja_nome: str | None, situacao: str | None) -> Usuario:
    return Usuario(
        id=row.id,
        loja_id=row.loja_id,
        loja_nome=loja_nome,
        email=row.email,
        senha_hash=row.senha_hash,
        senha_provisoria=row.senha_provisoria,
        ativo=row.ativo,
        ultimo_login_em=row.ultimo_login_em,
        situacao_agente=None if situacao is None else SituacaoAgente(situacao),
        admin=row.admin,
        papel=_papel_de(row),
        vendedor_id=row.vendedor_id,
        nome=row.nome,
    )


class RepositorioUsuariosSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def _um(self, *condicoes: object) -> Usuario | None:
        consulta = (
            select(UsuarioRow, Loja.nome, Loja.situacao_agente)
            .outerjoin(Loja, Loja.id == UsuarioRow.loja_id)
            .where(*condicoes)  # type: ignore[arg-type]
        )
        achado = (await self._s.execute(consulta)).first()
        return None if achado is None else _para_usuario(achado[0], achado[1], achado[2])

    async def obter_por_email(self, email: str) -> Usuario | None:
        return await self._um(UsuarioRow.email == normalizar_email(email))

    async def obter_por_id(self, usuario_id: UUID) -> Usuario | None:
        return await self._um(UsuarioRow.id == usuario_id)

    async def _adicionar(self, row: UsuarioRow) -> Usuario:
        self._s.add(row)
        await self._s.flush()
        criado = await self.obter_por_id(row.id)
        assert criado is not None
        return criado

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
        return await self._adicionar(
            UsuarioRow(
                loja_id=loja_id,
                email=normalizar_email(email),
                senha_hash=senha_hash,
                senha_provisoria=senha_provisoria,
                papel=papel.value,
                vendedor_id=vendedor_id,
                nome=nome,
            )
        )

    async def criar_admin(self, email: str, senha_hash: str) -> Usuario:
        return await self._adicionar(
            UsuarioRow(
                loja_id=None,
                email=normalizar_email(email),
                senha_hash=senha_hash,
                senha_provisoria=True,
                admin=True,
            )
        )

    async def atualizar_senha(
        self, usuario_id: UUID, senha_hash: str, *, senha_provisoria: bool
    ) -> None:
        await self._s.execute(
            update(UsuarioRow)
            .where(UsuarioRow.id == usuario_id)
            .values(senha_hash=senha_hash, senha_provisoria=senha_provisoria)
        )

    async def registrar_login(self, usuario_id: UUID, quando: datetime) -> None:
        await self._s.execute(
            update(UsuarioRow).where(UsuarioRow.id == usuario_id).values(ultimo_login_em=quando)
        )

    async def definir_ativo(self, usuario_id: UUID, ativo: bool) -> None:
        await self._s.execute(
            update(UsuarioRow).where(UsuarioRow.id == usuario_id).values(ativo=ativo)
        )

    async def listar_admins(self) -> list[Usuario]:
        consulta = (
            select(UsuarioRow, Loja.nome, Loja.situacao_agente)
            .outerjoin(Loja, Loja.id == UsuarioRow.loja_id)
            .where(UsuarioRow.admin.is_(True))
            .order_by(UsuarioRow.email)
        )
        return [_para_usuario(u, nome, sit) for u, nome, sit in (await self._s.execute(consulta))]
