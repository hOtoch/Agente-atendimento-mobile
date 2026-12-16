"""Repositorio SQL da gestao de acessos: logins da loja e o vinculo com o vendedor."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import UsuarioRow, Vendedor
from app.application.auth.modelos import Acesso, VendedorParaAcesso
from app.domain.acesso import Papel


def _acesso(row: UsuarioRow, vendedor_nome: str | None) -> Acesso:
    return Acesso(
        usuario_id=row.id,
        email=row.email,
        papel=Papel.GERENTE if row.papel is None else Papel(row.papel),  # nulo vale gerente
        nome=row.nome,
        vendedor_id=row.vendedor_id,
        vendedor_nome=vendedor_nome,
        ativo=row.ativo,
        ultimo_login_em=row.ultimo_login_em,
    )


class RepositorioAcessosSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def listar(self, loja_id: UUID) -> list[Acesso]:
        consulta = (
            select(UsuarioRow, Vendedor.nome)
            .outerjoin(Vendedor, Vendedor.id == UsuarioRow.vendedor_id)
            .where(UsuarioRow.loja_id == loja_id, UsuarioRow.admin.is_(False))
            .order_by(UsuarioRow.email)
        )
        return [_acesso(u, nome) for u, nome in (await self._s.execute(consulta))]

    async def obter(self, loja_id: UUID, usuario_id: UUID) -> Acesso | None:
        consulta = (
            select(UsuarioRow, Vendedor.nome)
            .outerjoin(Vendedor, Vendedor.id == UsuarioRow.vendedor_id)
            .where(
                UsuarioRow.id == usuario_id,
                UsuarioRow.loja_id == loja_id,
                UsuarioRow.admin.is_(False),
            )
            .execution_options(populate_existing=True)
        )
        achado = (await self._s.execute(consulta)).first()
        return None if achado is None else _acesso(achado[0], achado[1])

    async def vendedor(self, loja_id: UUID, vendedor_id: UUID) -> VendedorParaAcesso | None:
        row = (
            await self._s.execute(
                select(Vendedor).where(Vendedor.id == vendedor_id, Vendedor.loja_id == loja_id)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        com_login = (
            await self._s.execute(
                select(UsuarioRow.id).where(
                    UsuarioRow.vendedor_id == vendedor_id, UsuarioRow.ativo.is_(True)
                )
            )
        ).first()
        return VendedorParaAcesso(row.id, row.nome, row.ativo, com_login is not None)

    async def gerentes_ativos(self, loja_id: UUID) -> list[UUID]:
        # papel nulo num login de loja vale gerente (migracao aditiva, rollback do CD)
        consulta = select(UsuarioRow.id).where(
            UsuarioRow.loja_id == loja_id,
            UsuarioRow.admin.is_(False),
            UsuarioRow.ativo.is_(True),
            UsuarioRow.papel.is_(None) | (UsuarioRow.papel == Papel.GERENTE.value),
        )
        return list((await self._s.execute(consulta)).scalars())

    async def liberar_vendedor(self, vendedor_id: UUID, *, exceto: UUID | None) -> None:
        condicoes = [UsuarioRow.vendedor_id == vendedor_id, UsuarioRow.ativo.is_(False)]
        if exceto is not None:
            condicoes.append(UsuarioRow.id != exceto)
        await self._s.execute(update(UsuarioRow).where(*condicoes).values(vendedor_id=None))

    async def reativar(
        self,
        usuario_id: UUID,
        *,
        senha_hash: str,
        papel: Papel,
        vendedor_id: UUID | None,
        nome: str | None,
    ) -> None:
        await self._s.execute(
            update(UsuarioRow)
            .where(UsuarioRow.id == usuario_id)
            .values(
                ativo=True,
                senha_hash=senha_hash,
                senha_provisoria=True,
                papel=papel.value,
                vendedor_id=vendedor_id,
                nome=nome,
            )
        )

    async def desativar_de_vendedores(
        self, loja_id: UUID, vendedor_ids: Sequence[UUID]
    ) -> list[UUID]:
        if not vendedor_ids:
            return []
        resultado = await self._s.execute(
            update(UsuarioRow)
            .where(
                UsuarioRow.loja_id == loja_id,
                UsuarioRow.admin.is_(False),
                UsuarioRow.ativo.is_(True),
                UsuarioRow.papel == Papel.VENDEDOR.value,
                UsuarioRow.vendedor_id.in_(list(vendedor_ids)),
            )
            .values(ativo=False)
            .returning(UsuarioRow.id)
        )
        return list(resultado.scalars())
