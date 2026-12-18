"""Handlers de erro: corpo `{"erros": [{"caminho", "mensagem"}]}` para 422 e 404."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.application.apontamentos import (
    ApontamentoNaoEncontrado,
    MensagemNaoApontavel,
    MensagemNaoEncontrada,
)
from app.application.auth.acessos import (
    AcessoNaoEncontrado,
    EmailJaTemAcesso,
    UltimoGerente,
    VendedorJaTemAcesso,
)
from app.application.auth.contas import EmailJaCadastrado, UsuarioNaoEncontrado
from app.application.auth.modelos import (
    AdminNaoAutorizado,
    CredenciaisInvalidas,
    LojaNaoAutorizada,
    MuitasTentativas,
    SessaoInvalida,
    TrocaSenhaInvalida,
    VerificacaoHumanaFalhou,
)
from app.application.cadastro_erp import (
    ConfirmacaoIncompleta,
    ItemNaoImportado,
    NaoEstavaIgnorado,
    PendenteJaResolvido,
)
from app.application.cadastro_erp import LojaSemConexaoErp as CadastroSemConexaoErp
from app.application.config.casos_de_uso import EstoqueVemDoErp, TaxasVemDoErp
from app.application.config.credencial_erp import CofreIndisponivel
from app.application.config.modelos import ErroCampo, ErrosDeValidacao, LojaNaoEncontrada
from app.application.config.vendedores_erp import (
    MENSAGEM_SEM_CHAVE,
    ErpCredencialInvalida,
    ErpIndisponivel,
    ErpRespostaVazia,
    ErroIntegracaoErp,
    LojaSemConexaoErp,
)
from app.application.config.vendedores_erp import ErpNaoConfigurado as VendedoresErpNaoConfigurado
from app.application.estoque_erp import ConexaoErpNaoConfigurada, LojaSemChaveErp
from app.application.fotos import FotoNaoEncontrada
from app.application.handoff import ConflitoDono, LeadNaoEncontrado, VendedorNaoEncontrado
from app.application.midia import MidiaGrandeDemais, MidiaNaoEncontrada, TipoMidiaNaoSuportado
from app.application.painel.casos_de_uso import MovimentoEtapaInvalido
from app.application.perfil_atendimento.casos_de_uso import SemPerfilEmUso
from app.application.qualidade.consultar import ViolacaoNaoEncontrada
from app.application.regras_equipe import RegraNaoEncontrada
from app.application.simulador.depuracao import SessaoSimuladorNaoEncontrada
from app.application.whatsapp import ErroGateway
from app.domain.apontamentos import ApontamentoInvalido, ApontamentoTravado, LimiteDeRegras
from app.domain.credencial_erp import CredencialInvalida
from app.domain.onboarding import LiberacaoSemEnvio, OnboardingIncompleto, TransicaoInvalida
from app.domain.perfil_atendimento import TransicaoPerfilInvalida


def _caminho(loc: Sequence[str | int]) -> str:
    partes = [p for p in loc if p not in ("body", "path", "query")]
    texto = ""
    for p in partes:
        texto += f"[{p}]" if isinstance(p, int) else (f".{p}" if texto else str(p))
    return texto


def _mensagem(erro: dict[str, Any]) -> str:
    tipo = str(erro.get("type", ""))
    if tipo == "missing":
        return "Campo obrigatório."
    if tipo.endswith(("_type", "_parsing", "_from_float")) or tipo in ("bool_parsing", "int_type"):
        return "Valor inválido."
    return str(erro.get("msg", "Valor inválido."))


def _corpo(erros: Sequence[ErroCampo], **extra: Any) -> dict[str, Any]:
    return {"erros": [{"caminho": e.caminho, "mensagem": e.mensagem} for e in erros], **extra}


def registrar_handlers(app: FastAPI) -> None:
    @app.exception_handler(ErrosDeValidacao)
    async def _validacao(_: Request, exc: ErrosDeValidacao) -> JSONResponse:
        return JSONResponse(_corpo(exc.erros), status_code=422)

    @app.exception_handler(RequestValidationError)
    async def _requisicao(_: Request, exc: RequestValidationError) -> JSONResponse:
        erros = [ErroCampo(_caminho(e["loc"]), _mensagem(e)) for e in exc.errors()]
        # sem o `input` de cada erro: a resposta nunca devolve o valor enviado (pode ser segredo)
        detalhes = [{k: v for k, v in e.items() if k != "input"} for e in exc.errors()]
        return JSONResponse(
            _corpo(erros, detail=jsonable_encoder(detalhes, custom_encoder={Exception: str})),
            status_code=422,
        )

    @app.exception_handler(CredenciaisInvalidas)
    async def _credenciais(_: Request, exc: CredenciaisInvalidas) -> JSONResponse:
        erro = ErroCampo("credenciais", str(exc))
        return JSONResponse(_corpo([erro]), status_code=401)

    @app.exception_handler(MuitasTentativas)
    async def _muitas_tentativas(_: Request, exc: MuitasTentativas) -> JSONResponse:
        # corpo generico: igual para e-mail existente ou nao
        return JSONResponse(
            _corpo([ErroCampo("login", str(exc))]),
            status_code=429,
            headers={"Retry-After": str(exc.segundos)},
        )

    @app.exception_handler(VerificacaoHumanaFalhou)
    async def _verificacao_humana(_: Request, __: VerificacaoHumanaFalhou) -> JSONResponse:
        # o painel reconhece este codigo para reiniciar o widget do Turnstile
        return JSONResponse({"detail": "verificacao_humana"}, status_code=400)

    @app.exception_handler(SessaoInvalida)
    async def _sessao(_: Request, exc: SessaoInvalida) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("sessao", str(exc))]), status_code=401)

    @app.exception_handler(LojaNaoAutorizada)
    async def _loja_nao_autorizada(_: Request, exc: LojaNaoAutorizada) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("loja_id", str(exc))]), status_code=403)

    @app.exception_handler(AdminNaoAutorizado)
    async def _admin_nao_autorizado(_: Request, exc: AdminNaoAutorizado) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("admin", str(exc))]), status_code=403)

    @app.exception_handler(TrocaSenhaInvalida)
    async def _troca_senha(_: Request, exc: TrocaSenhaInvalida) -> JSONResponse:
        campo = "senha_atual" if exc.motivo.value == "senha_atual_incorreta" else "senha_nova"
        return JSONResponse(
            _corpo([ErroCampo(campo, str(exc))], motivo=exc.motivo.value), status_code=400
        )

    @app.exception_handler(LojaNaoEncontrada)
    async def _loja(_: Request, exc: LojaNaoEncontrada) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("loja_id", "Loja não encontrada.")]), status_code=404)

    @app.exception_handler(ViolacaoNaoEncontrada)
    async def _violacao(_: Request, exc: ViolacaoNaoEncontrada) -> JSONResponse:
        erro = ErroCampo("violacao_id", "Violação não encontrada.")
        return JSONResponse(_corpo([erro]), status_code=404)

    # --- erros apontados e regras da equipe (spec 033): `caminho` = o campo do 422 ---
    @app.exception_handler(ApontamentoInvalido)
    async def _apontamento_invalido(_: Request, exc: ApontamentoInvalido) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo(exc.campo, exc.mensagem)]), status_code=422)

    @app.exception_handler(MensagemNaoApontavel)
    async def _mensagem_nao_apontavel(_: Request, exc: MensagemNaoApontavel) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("mensagem_id", str(exc))]), status_code=422)

    @app.exception_handler(ApontamentoTravado)
    async def _apontamento_travado(_: Request, exc: ApontamentoTravado) -> JSONResponse:
        corpo = _corpo([ErroCampo("apontamento_id", str(exc))], codigo="apontamento_travado")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(LimiteDeRegras)
    async def _limite_de_regras(_: Request, exc: LimiteDeRegras) -> JSONResponse:
        corpo = _corpo([ErroCampo("regra", str(exc))], codigo="limite_regras")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(ApontamentoNaoEncontrado)
    async def _apontamento_nao_encontrado(
        _: Request, exc: ApontamentoNaoEncontrado
    ) -> JSONResponse:
        erro = ErroCampo("apontamento_id", "Apontamento não encontrado.")
        return JSONResponse(_corpo([erro]), status_code=404)

    @app.exception_handler(MensagemNaoEncontrada)
    async def _mensagem_nao_encontrada(_: Request, exc: MensagemNaoEncontrada) -> JSONResponse:
        erro = ErroCampo("mensagem_id", "Mensagem não encontrada.")
        return JSONResponse(_corpo([erro]), status_code=404)

    @app.exception_handler(RegraNaoEncontrada)
    async def _regra_nao_encontrada(_: Request, exc: RegraNaoEncontrada) -> JSONResponse:
        erro = ErroCampo("regra_id", "Regra não encontrada.")
        return JSONResponse(_corpo([erro]), status_code=404)

    @app.exception_handler(OnboardingIncompleto)
    async def _onboarding_incompleto(_: Request, exc: OnboardingIncompleto) -> JSONResponse:
        erros = [ErroCampo("onboarding", p) for p in exc.pendencias]
        return JSONResponse(_corpo(erros), status_code=409)

    @app.exception_handler(TransicaoInvalida)
    async def _transicao_invalida(_: Request, exc: TransicaoInvalida) -> JSONResponse:
        mensagem = _MENSAGEM_TRANSICAO.get(exc.acao, str(exc))
        corpo = _corpo([ErroCampo("onboarding", mensagem)], codigo="transicao_invalida")
        return JSONResponse(corpo, status_code=409)

    # --- operacao das lojas pelo admin (`/admin/lojas`): `codigo` estavel para a tela ---
    @app.exception_handler(LiberacaoSemEnvio)
    async def _liberacao_sem_envio(_: Request, exc: LiberacaoSemEnvio) -> JSONResponse:
        corpo = _corpo([ErroCampo("onboarding", str(exc))], codigo="sem_envio")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(EmailJaCadastrado)
    async def _email_ja_cadastrado(_: Request, exc: EmailJaCadastrado) -> JSONResponse:
        erro = ErroCampo("email", "Já existe um login com esse e-mail.")
        return JSONResponse(_corpo([erro], codigo="email_ja_cadastrado"), status_code=409)

    @app.exception_handler(UsuarioNaoEncontrado)
    async def _usuario_nao_encontrado(_: Request, exc: UsuarioNaoEncontrado) -> JSONResponse:
        erro = ErroCampo("loja_id", "A loja ainda não tem um login de dono.")
        return JSONResponse(_corpo([erro], codigo="loja_sem_dono"), status_code=404)

    # --- acessos da equipe da loja (spec 046): `codigo` estavel para a tela ---
    @app.exception_handler(EmailJaTemAcesso)
    async def _email_ja_tem_acesso(_: Request, exc: EmailJaTemAcesso) -> JSONResponse:
        corpo = _corpo([ErroCampo("email", str(exc))], codigo="email_ja_tem_acesso")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(VendedorJaTemAcesso)
    async def _vendedor_ja_tem_acesso(_: Request, exc: VendedorJaTemAcesso) -> JSONResponse:
        corpo = _corpo([ErroCampo("vendedor_id", str(exc))], codigo="vendedor_ja_tem_acesso")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(UltimoGerente)
    async def _ultimo_gerente(_: Request, exc: UltimoGerente) -> JSONResponse:
        corpo = _corpo([ErroCampo("usuario_id", str(exc))], codigo="ultimo_gerente")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(AcessoNaoEncontrado)
    async def _acesso_nao_encontrado(_: Request, exc: AcessoNaoEncontrado) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("usuario_id", str(exc))]), status_code=404)

    @app.exception_handler(SemPerfilEmUso)
    async def _sem_perfil_em_uso(_: Request, exc: SemPerfilEmUso) -> JSONResponse:
        corpo = _corpo([ErroCampo("perfil", str(exc))], codigo="sem_perfil_em_uso")
        return JSONResponse(corpo, status_code=404)

    @app.exception_handler(TransicaoPerfilInvalida)
    async def _transicao_perfil_invalida(_: Request, exc: TransicaoPerfilInvalida) -> JSONResponse:
        corpo = _corpo([ErroCampo("perfil", str(exc))], codigo="transicao_invalida")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(LeadNaoEncontrado)
    async def _lead(_: Request, exc: LeadNaoEncontrado) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("lead_id", "Lead não encontrado.")]), status_code=404)

    @app.exception_handler(VendedorNaoEncontrado)
    async def _vendedor(_: Request, exc: VendedorNaoEncontrado) -> JSONResponse:
        erro = ErroCampo("vendedor_id", "Vendedor não encontrado.")
        return JSONResponse(_corpo([erro]), status_code=404)

    @app.exception_handler(MovimentoEtapaInvalido)
    async def _movimento(_: Request, exc: MovimentoEtapaInvalido) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("etapa", exc.motivo)]), status_code=409)

    @app.exception_handler(ConflitoDono)
    async def _dono(_: Request, exc: ConflitoDono) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("dono", exc.motivo)]), status_code=409)

    @app.exception_handler(TipoMidiaNaoSuportado)
    async def _tipo_midia(_: Request, exc: TipoMidiaNaoSuportado) -> JSONResponse:
        erro = ErroCampo("arquivo", "Tipo de arquivo não suportado.")
        return JSONResponse(_corpo([erro]), status_code=415)

    @app.exception_handler(MidiaGrandeDemais)
    async def _midia_grande(_: Request, exc: MidiaGrandeDemais) -> JSONResponse:
        mb = exc.limite_bytes / (1024 * 1024)
        erro = ErroCampo("arquivo", f"Arquivo acima do limite de {mb:g} MB.")
        return JSONResponse(_corpo([erro]), status_code=413)

    @app.exception_handler(MidiaNaoEncontrada)
    async def _midia(_: Request, exc: MidiaNaoEncontrada) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("nome", "Mídia não encontrada.")]), status_code=404)

    @app.exception_handler(FotoNaoEncontrada)
    async def _foto(_: Request, exc: FotoNaoEncontrada) -> JSONResponse:
        return JSONResponse(_corpo([ErroCampo("foto_id", "Foto não encontrada.")]), status_code=404)

    @app.exception_handler(SessaoSimuladorNaoEncontrada)
    async def _sessao_simulador(_: Request, exc: SessaoSimuladorNaoEncontrada) -> JSONResponse:
        erro = ErroCampo("sessao", "Sessão do simulador não encontrada.")
        return JSONResponse(_corpo([erro]), status_code=404)

    @app.exception_handler(ErroGateway)
    async def _gateway(_: Request, exc: ErroGateway) -> JSONResponse:
        erro = ErroCampo("whatsapp", "Não foi possível falar com o WhatsApp (Evolution API).")
        return JSONResponse(_corpo([erro]), status_code=502)

    # --- chave do Mercado Phone por loja: `codigo` estavel para a tela ---
    @app.exception_handler(LojaSemChaveErp)
    async def _erp_sem_chave(_: Request, exc: LojaSemChaveErp) -> JSONResponse:
        corpo = _corpo([ErroCampo("erp", MENSAGEM_SEM_CHAVE)], codigo="sem_chave")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(CredencialInvalida)
    async def _credencial_invalida(_: Request, exc: CredencialInvalida) -> JSONResponse:
        # a mensagem e fixa: o texto colado (que pode ser uma chave) nunca volta na resposta
        corpo = _corpo([ErroCampo("chave", str(exc))], codigo="credencial_invalida")
        return JSONResponse(corpo, status_code=422)

    @app.exception_handler(CofreIndisponivel)
    async def _cofre_indisponivel(_: Request, exc: CofreIndisponivel) -> JSONResponse:
        mensagem = "O servidor não está pronto para guardar chaves; fale com a equipe."
        corpo = _corpo([ErroCampo("chave", mensagem)], codigo="cofre_indisponivel")
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(TaxasVemDoErp)
    async def _taxas_do_erp(_: Request, exc: TaxasVemDoErp) -> JSONResponse:
        # `mensagem` no topo e o texto pronto para o painel (a tabela vem do ERP, so leitura)
        corpo = _corpo([ErroCampo("taxas", str(exc))], codigo="taxas_do_erp", mensagem=str(exc))
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(EstoqueVemDoErp)
    async def _estoque_do_erp(_: Request, exc: EstoqueVemDoErp) -> JSONResponse:
        # `mensagem` no topo e o texto pronto para o painel (o estoque vem do ERP, so leitura)
        corpo = _corpo([ErroCampo("estoque", str(exc))], codigo="estoque_do_erp", mensagem=str(exc))
        return JSONResponse(corpo, status_code=409)

    @app.exception_handler(ConexaoErpNaoConfigurada)
    async def _conexao_erp(_: Request, exc: ConexaoErpNaoConfigurada) -> JSONResponse:
        erro = ErroCampo("conexao", "Configure e salve a conexão com o ERP antes de usar.")
        return JSONResponse(_corpo([erro]), status_code=409)

    # --- cadastro do ERP da loja (spec 049): `codigo` estavel para a tela ---
    @app.exception_handler(CadastroSemConexaoErp)
    async def _cadastro_sem_conexao(_: Request, exc: CadastroSemConexaoErp) -> JSONResponse:
        erro = ErroCampo("erp", "Conecte o ERP em Ajustes antes de usar.")
        return JSONResponse(_corpo([erro], codigo="sem_conexao_erp"), status_code=409)

    @app.exception_handler(PendenteJaResolvido)
    async def _pendente_ja_resolvido(_: Request, exc: PendenteJaResolvido) -> JSONResponse:
        erro = ErroCampo("erp_produto_id", str(exc))
        return JSONResponse(_corpo([erro], codigo="ja_resolvido"), status_code=409)

    @app.exception_handler(ConfirmacaoIncompleta)
    async def _confirmacao_incompleta(_: Request, exc: ConfirmacaoIncompleta) -> JSONResponse:
        corpo = _corpo(
            [ErroCampo("confirmacao", str(exc))],
            codigo="confirmacao_incompleta",
            motivos=[m.value for m in exc.motivos],
        )
        return JSONResponse(corpo, status_code=422)

    @app.exception_handler(ItemNaoImportado)
    async def _item_nao_importado(_: Request, exc: ItemNaoImportado) -> JSONResponse:
        erro = ErroCampo("sku", str(exc))
        return JSONResponse(_corpo([erro], codigo="item_nao_importado"), status_code=404)

    @app.exception_handler(NaoEstavaIgnorado)
    async def _nao_estava_ignorado(_: Request, exc: NaoEstavaIgnorado) -> JSONResponse:
        erro = ErroCampo("erp_produto_id", str(exc))
        return JSONResponse(_corpo([erro], codigo="nao_ignorado"), status_code=404)

    # --- integracao com o ERP (vendedores): mensagem pronta para o painel, sem segredos ---
    @app.exception_handler(ErroIntegracaoErp)
    async def _integracao_erp(_: Request, exc: ErroIntegracaoErp) -> JSONResponse:
        status = _STATUS_ERP.get(type(exc), 502)
        extra = {"codigo": "sem_chave"} if isinstance(exc, VendedoresErpNaoConfigurado) else {}
        return JSONResponse(_corpo([ErroCampo("erp", exc.mensagem)], **extra), status_code=status)


_MENSAGEM_TRANSICAO = {
    "enviar": "Onboarding já enviado.",
    "salvar o negócio": "A loja já foi liberada: as respostas do negócio ficam só para consulta.",
}

_STATUS_ERP: dict[type[ErroIntegracaoErp], int] = {
    LojaSemConexaoErp: 409,
    VendedoresErpNaoConfigurado: 409,
    ErpIndisponivel: 503,
    ErpRespostaVazia: 409,
    ErpCredencialInvalida: 502,
}
