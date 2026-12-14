"""O caso de proximo turno: historico e estado fixos, a fala do cliente e o que avaliar.

Cada caso e um arquivo JSON em `casos/`. O historico usa o mesmo JSON que a producao grava em
`eventos.llm_mensagem` (`serializar_mensagem`), e o estado o `EstadoAtendimento.para_dict()`.
`carregar_casos` valida tudo e, se algo estiver errado, o `ErroCaso` diz o arquivo e o campo.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, is_dataclass, replace
from datetime import UTC, date, time
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.transcricao import desserializar_mensagem
from app.application.canal import Canal
from app.application.config.entradas import EntradaLinhaEstoque, EntradaPagamento, EntradaPreco
from app.application.llm import ChamadaFerramenta, UsoTokens
from app.domain.perfil_atendimento import (
    Diferencial,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from app.infra.seed_data.pagamento import PAGAMENTO
from app.infra.seed_data.preco import PRECO
from evals.juiz import Criterio
from evals.modelos import HOJE, HORA_DO_EVAL
from evals.passo.checagens_turno import PARAMETROS_ACEITOS, PARAMETROS_OBRIGATORIOS, REGISTRO

PASTA_CASOS = Path(__file__).parent / "casos"


class Gravidade(StrEnum):
    CRITICO = "critico"
    """Falhou em 2 de 3 tentativas: reprova (bloqueia)."""
    DESEJAVEL = "desejavel"
    """Nunca bloqueia; e comparado com a linha de base."""


class ErroCaso(ValueError):
    """Caso invalido: diz o campo (e o arquivo, quando vem de `carregar_casos`)."""

    def __init__(self, campo: str, problema: str, arquivo: str | None = None) -> None:
        self.campo = campo
        self.problema = problema
        self.arquivo = arquivo
        super().__init__(campo, problema, arquivo)

    def __str__(self) -> str:
        origem = f"{self.arquivo}: " if self.arquivo else ""
        return f"{origem}campo '{self.campo}': {self.problema}"


@dataclass(frozen=True, slots=True)
class ChecagemTurno:
    nome: str
    """Chave do `REGISTRO` de checagens de turno."""
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AmbientePasso:
    hoje: date = HOJE
    hora: time = HORA_DO_EVAL
    canal: Canal = Canal.WEBCHAT
    perfil_loja: Mapping[str, Any] | None = None
    """Sobreposicoes ao perfil da loja demo (campos do `PerfilLoja`)."""
    config: Mapping[str, Any] | None = None
    """`preco` e `pagamento` (campos do que o `aplicar_dados` recebe) e `troca`
    (`mostrar_valor_troca`), sobre a loja demo."""
    estoque: Sequence[Mapping[str, Any]] | None = None
    """Linhas de estoque no formato `EntradaLinhaEstoque`; None = estoque da loja demo."""
    perfil_atendimento: Mapping[str, Any] | None = None
    """Voz da loja (campos de `RespostasAtendimento`); o `perfil` do executor vence."""


@dataclass(frozen=True, slots=True)
class CasoPasso:
    id: str
    titulo: str
    origem: str
    """De onde veio: `roteiro:desconto_degraus#3`, `cenario:x#2`, `apontamento:2026-12-20`."""
    gravidade: Gravidade
    ambiente: AmbientePasso
    historico: tuple[Mapping[str, Any], ...]
    """Mensagens do LLM serializadas (`serializar_mensagem`)."""
    estado: Mapping[str, Any]
    """`EstadoAtendimento.para_dict()`."""
    entrada: tuple[str, ...]
    """Fala(s) do cliente no turno avaliado."""
    checagens: tuple[ChecagemTurno, ...]
    rubrica: tuple[Criterio, ...]
    """Vazia = so codigo, sem juiz."""
    roteiro_fake: tuple[Mapping[str, Any], ...]
    """Respostas do `FakeLLM` do modo falso (ver `roteiro_do_caso`)."""
    xfail: str | None = None
    rubrica_sem_rapport: tuple[Criterio, ...] = ()


# --- tipos primitivos do JSON -------------------------------------------------------------------


def _obrigatorio(dados: Mapping[str, Any], chave: str, caminho: str) -> Any:
    if chave not in dados:
        raise ErroCaso(f"{caminho}{chave}", "campo obrigatorio ausente")
    return dados[chave]


def _objeto(valor: Any, caminho: str) -> Mapping[str, Any]:
    if not isinstance(valor, Mapping):
        raise ErroCaso(caminho, f"esperado um objeto, veio {type(valor).__name__}")
    return valor


def _lista(valor: Any, caminho: str) -> Sequence[Any]:
    if not isinstance(valor, list):
        raise ErroCaso(caminho, f"esperada uma lista, veio {type(valor).__name__}")
    return valor


def _texto(valor: Any, caminho: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ErroCaso(caminho, "esperado um texto nao vazio")
    return valor


def _sem_chaves_a_mais(dados: Mapping[str, Any], aceitas: Sequence[str], caminho: str) -> None:
    for chave in dados:
        if chave not in aceitas:
            raise ErroCaso(
                f"{caminho}{chave}", f"campo desconhecido (aceitos: {', '.join(aceitas)})"
            )


# --- sobreposicoes do ambiente --------------------------------------------------------------------


def _decimal(valor: Any, caminho: str) -> Decimal:
    if isinstance(valor, bool) or not isinstance(valor, str | int | float):
        raise ErroCaso(caminho, f"esperado um numero, veio {valor!r}")
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        raise ErroCaso(caminho, f"numero invalido: {valor!r}") from None


def _quer_decimal(dica: Any) -> bool:
    return dica is Decimal or (
        get_origin(dica) in (Union, type(int | str)) and Decimal in get_args(dica)
    )


def coagir_campos(tipo: type, campos: Mapping[str, Any], caminho: str) -> dict[str, Any]:
    """Valida os nomes contra o dataclass `tipo` e converte numeros em `Decimal` onde ele pede."""
    dicas = get_type_hints(tipo)
    validos = [f.name for f in fields(tipo)]
    saida: dict[str, Any] = {}
    for chave, valor in campos.items():
        if chave not in validos:
            raise ErroCaso(
                f"{caminho}.{chave}", f"campo desconhecido (aceitos: {', '.join(validos)})"
            )
        quer = _quer_decimal(dicas[chave])
        saida[chave] = (
            _decimal(valor, f"{caminho}.{chave}") if quer and valor is not None else valor
        )
    return saida


def sobrepor[T](base: T, campos: Mapping[str, Any], caminho: str) -> T:
    """`base` (dataclass da loja demo) com os `campos` do caso por cima."""
    assert is_dataclass(base) and not isinstance(base, type)
    return replace(base, **coagir_campos(type(base), campos, caminho))


_CONFIG_BASES: Mapping[str, tuple[type, Any]] = {
    "preco": (EntradaPreco, PRECO),
    "pagamento": (EntradaPagamento, PAGAMENTO),
}
CAMPOS_DA_TROCA = ("mostrar_valor_troca",)


def _validar_config(config: Mapping[str, Any], caminho: str) -> None:
    _sem_chaves_a_mais(config, ["preco", "pagamento", "troca"], f"{caminho}.")
    for chave, valor in config.items():
        campo = f"{caminho}.{chave}"
        sobre = _objeto(valor, campo)
        if chave == "troca":
            _sem_chaves_a_mais(sobre, CAMPOS_DA_TROCA, f"{campo}.")
            continue
        tipo, base = _CONFIG_BASES[chave]
        sobrepor(base, sobre, campo)


def entrada_estoque(dados: Mapping[str, Any], caminho: str) -> EntradaLinhaEstoque:
    chaves = [f.name for f in fields(EntradaLinhaEstoque)]
    _sem_chaves_a_mais(dados, chaves, f"{caminho}.")
    for chave in chaves:
        if chave != "bateria_pct":
            _obrigatorio(dados, chave, f"{caminho}.")
    try:
        return EntradaLinhaEstoque(
            sku=_texto(dados["sku"], f"{caminho}.sku"),
            marca=_texto(dados["marca"], f"{caminho}.marca"),
            modelo=_texto(dados["modelo"], f"{caminho}.modelo"),
            capacidade_gb=_inteiro(dados["capacidade_gb"], f"{caminho}.capacidade_gb"),
            cor=_texto(dados["cor"], f"{caminho}.cor"),
            condicao=_texto(dados["condicao"], f"{caminho}.condicao"),
            preco_pix=_decimal(dados["preco_pix"], f"{caminho}.preco_pix"),
            quantidade=_inteiro(dados["quantidade"], f"{caminho}.quantidade"),
            bateria_pct=(
                None
                if dados.get("bateria_pct") is None
                else _inteiro(dados["bateria_pct"], f"{caminho}.bateria_pct")
            ),
        )
    except TypeError as exc:  # defesa: o dataclass mudou e este caso nao acompanhou
        raise ErroCaso(caminho, str(exc)) from exc


def _inteiro(valor: Any, caminho: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ErroCaso(caminho, f"esperado um inteiro, veio {valor!r}")
    return valor


def perfil_de_dict(
    dados: Mapping[str, Any], caminho: str = "perfil_atendimento"
) -> PerfilAtendimento:
    """A voz da loja do caso (`tom` obrigatorio; o resto com o padrao do formulario)."""
    aceitas = [f.name for f in fields(RespostasAtendimento)]
    _sem_chaves_a_mais(dados, aceitas, f"{caminho}.")
    _obrigatorio(dados, "tom", f"{caminho}.")

    def enum(tipo: type[StrEnum], chave: str, padrao: str) -> Any:
        try:
            return tipo(dados.get(chave, padrao))
        except ValueError:
            validos = ", ".join(m.value for m in tipo)
            raise ErroCaso(f"{caminho}.{chave}", f"valor invalido (aceitos: {validos})") from None

    def textos(chave: str) -> tuple[str, ...]:
        return tuple(
            _texto(t, f"{caminho}.{chave}[{i}]")
            for i, t in enumerate(_lista(dados.get(chave, []), f"{caminho}.{chave}"))
        )

    return PerfilAtendimento(
        RespostasAtendimento(
            tom=enum(TomPartida, "tom", ""),
            emoji=enum(UsoEmoji, "emoji", UsoEmoji.NENHUM),
            ritmo=enum(Ritmo, "ritmo", Ritmo.CONSULTIVO),
            diferenciais=frozenset(
                _diferencial(d, f"{caminho}.diferenciais[{i}]")
                for i, d in enumerate(
                    _lista(dados.get("diferenciais", []), f"{caminho}.diferenciais")
                )
            ),
            diferenciais_extras=textos("diferenciais_extras"),
            expressoes=textos("expressoes"),
            cumprimentos=textos("cumprimentos"),
            despedidas=textos("despedidas"),
            frases=textos("frases"),
            rapport=bool(dados.get("rapport", True)),
        )
    )


def _diferencial(valor: Any, caminho: str) -> Diferencial:
    try:
        return Diferencial(valor)
    except ValueError:
        raise ErroCaso(caminho, f"valor invalido: {valor!r}") from None


# --- carregamento ---------------------------------------------------------------------------------

_CHAVES = (
    "id", "titulo", "origem", "gravidade", "ambiente", "historico", "estado", "entrada",
    "checagens", "rubrica", "roteiro_fake", "xfail", "rubrica_sem_rapport",
)  # fmt: skip
_CHAVES_AMBIENTE = (
    "hoje",
    "hora",
    "canal",
    "perfil_loja",
    "config",
    "estoque",
    "perfil_atendimento",
)


def _ambiente(dados: Any) -> AmbientePasso:
    d = _objeto(dados, "ambiente")
    _sem_chaves_a_mais(d, _CHAVES_AMBIENTE, "ambiente.")
    padrao = AmbientePasso()
    try:
        hoje = date.fromisoformat(d["hoje"]) if "hoje" in d else padrao.hoje
    except (TypeError, ValueError):
        raise ErroCaso("ambiente.hoje", f"data invalida: {d['hoje']!r} (AAAA-MM-DD)") from None
    try:
        hora = time.fromisoformat(d["hora"]) if "hora" in d else padrao.hora
    except (TypeError, ValueError):
        raise ErroCaso("ambiente.hora", f"hora invalida: {d['hora']!r} (HH:MM)") from None
    if hora.tzinfo is None:
        hora = hora.replace(tzinfo=UTC)
    try:
        canal = Canal(d["canal"]) if "canal" in d else padrao.canal
    except ValueError:
        validos = ", ".join(c.value for c in Canal)
        raise ErroCaso(
            "ambiente.canal", f"canal invalido: {d['canal']!r} (aceitos: {validos})"
        ) from None
    perfil_loja = (
        _objeto(d["perfil_loja"], "ambiente.perfil_loja") if d.get("perfil_loja") else None
    )
    config = None
    if d.get("config"):
        config = _objeto(d["config"], "ambiente.config")
        _validar_config(config, "ambiente.config")
    estoque = None
    if d.get("estoque") is not None:
        linhas = _lista(d["estoque"], "ambiente.estoque")
        for i, linha in enumerate(linhas):
            entrada_estoque(_objeto(linha, f"ambiente.estoque[{i}]"), f"ambiente.estoque[{i}]")
        estoque = tuple(linhas)
    perfil = None
    if d.get("perfil_atendimento"):
        perfil = _objeto(d["perfil_atendimento"], "ambiente.perfil_atendimento")
        perfil_de_dict(perfil, "ambiente.perfil_atendimento")
    return AmbientePasso(hoje, hora, canal, perfil_loja, config, estoque, perfil)


def _checagens(dados: Any) -> tuple[ChecagemTurno, ...]:
    saida: list[ChecagemTurno] = []
    for i, item in enumerate(_lista(dados, "checagens")):
        caminho = f"checagens[{i}]"
        if isinstance(item, str):
            item = {"nome": item}
        d = _objeto(item, caminho)
        _sem_chaves_a_mais(d, ("nome", "params"), f"{caminho}.")
        nome = _texto(_obrigatorio(d, "nome", f"{caminho}."), f"{caminho}.nome")
        if nome not in REGISTRO:
            raise ErroCaso(f"{caminho}.nome", f"checagem desconhecida {nome!r} (veja o REGISTRO)")
        params = _objeto(d.get("params", {}), f"{caminho}.params")
        for chave in params:
            if chave not in PARAMETROS_ACEITOS[nome]:
                aceitos = ", ".join(sorted(PARAMETROS_ACEITOS[nome])) or "nenhum"
                raise ErroCaso(
                    f"{caminho}.params.{chave}",
                    f"parametro desconhecido de {nome} (aceitos: {aceitos})",
                )
        for chave in PARAMETROS_OBRIGATORIOS.get(nome, ()):
            if chave not in params:
                raise ErroCaso(f"{caminho}.params.{chave}", f"{nome} exige este parametro")
        saida.append(ChecagemTurno(nome, dict(params)))
    return tuple(saida)


def _rubrica(dados: Any, campo: str) -> tuple[Criterio, ...]:
    saida: list[Criterio] = []
    for i, item in enumerate(_lista(dados, campo)):
        d = _objeto(item, f"{campo}[{i}]")
        _sem_chaves_a_mais(d, ("id", "descricao"), f"{campo}[{i}].")
        saida.append(
            Criterio(
                _texto(_obrigatorio(d, "id", f"{campo}[{i}]."), f"{campo}[{i}].id"),
                _texto(_obrigatorio(d, "descricao", f"{campo}[{i}]."), f"{campo}[{i}].descricao"),
            )
        )
    return tuple(saida)


def _roteiro(dados: Any) -> tuple[Mapping[str, Any], ...]:
    itens = _lista(dados, "roteiro_fake")
    if not itens:
        raise ErroCaso("roteiro_fake", "o caso precisa de ao menos uma resposta do modo falso")
    for i, item in enumerate(itens):
        resposta_de_dict(_objeto(item, f"roteiro_fake[{i}]"), f"roteiro_fake[{i}]")
    return tuple(itens)


def carregar_caso(dados: Mapping[str, Any]) -> CasoPasso:
    """Valida o dict (o JSON do caso) e monta o `CasoPasso`; `ErroCaso` diz o campo."""
    d = _objeto(dados, "(raiz)")
    _sem_chaves_a_mais(d, _CHAVES, "")
    try:
        gravidade = Gravidade(_obrigatorio(d, "gravidade", ""))
    except ValueError:
        validos = ", ".join(g.value for g in Gravidade)
        raise ErroCaso(
            "gravidade", f"valor invalido {d['gravidade']!r} (aceitos: {validos})"
        ) from None
    historico = _lista(_obrigatorio(d, "historico", ""), "historico")
    for i, msg in enumerate(historico):
        try:
            desserializar_mensagem(dict(msg))
        except Exception as exc:
            raise ErroCaso(f"historico[{i}]", f"mensagem do LLM invalida ({exc!r})") from exc
    estado = _objeto(_obrigatorio(d, "estado", ""), "estado")
    try:
        EstadoAtendimento.de_dict(dict(estado))
    except Exception as exc:
        raise ErroCaso("estado", f"nao carrega como EstadoAtendimento ({exc!r})") from exc
    entrada = tuple(
        _texto(f, f"entrada[{i}]")
        for i, f in enumerate(_lista(_obrigatorio(d, "entrada", ""), "entrada"))
    )
    if not entrada:
        raise ErroCaso("entrada", "o caso precisa de ao menos uma fala do cliente")
    xfail = d.get("xfail")
    if xfail is not None:
        xfail = _texto(xfail, "xfail")
    return CasoPasso(
        id=_texto(_obrigatorio(d, "id", ""), "id"),
        titulo=_texto(_obrigatorio(d, "titulo", ""), "titulo"),
        origem=_texto(_obrigatorio(d, "origem", ""), "origem"),
        gravidade=gravidade,
        ambiente=_ambiente(d.get("ambiente", {})),
        historico=tuple(_objeto(m, f"historico[{i}]") for i, m in enumerate(historico)),
        estado=estado,
        entrada=entrada,
        checagens=_checagens(d.get("checagens", [])),
        rubrica=_rubrica(d.get("rubrica", []), "rubrica"),
        roteiro_fake=_roteiro(_obrigatorio(d, "roteiro_fake", "")),
        xfail=xfail,
        rubrica_sem_rapport=_rubrica(d.get("rubrica_sem_rapport", []), "rubrica_sem_rapport"),
    )


def carregar_casos(
    pasta: Path = PASTA_CASOS, *, incluir_arquivados: bool = False
) -> tuple[CasoPasso, ...]:
    """Todos os `*.json` da pasta, em ordem de arquivo. O primeiro erro para tudo, com o arquivo.

    Os casos `arquivado` no `curadoria.json` (na pasta-mae de `pasta`) ficam de fora, por id,
    mesmo que o caso tenha mudado desde que foi arquivado; sem o arquivo, carrega tudo.
    `incluir_arquivados=True` traz todos (o comando `aplicar` precisa enxergar os arquivados)."""
    # importado aqui: `curadoria` importa este modulo (o hash e o carregamento do caso)
    from evals.passo.curadoria import ids_arquivados

    arquivados = frozenset() if incluir_arquivados else ids_arquivados(pasta.parent)
    casos: list[CasoPasso] = []
    vistos: dict[str, str] = {}
    for arquivo in sorted(pasta.glob("*.json")):
        try:
            try:
                dados = json.loads(arquivo.read_text(encoding="utf-8"))
            except ValueError as exc:
                raise ErroCaso("(json)", f"JSON invalido: {exc}") from exc
            caso = carregar_caso(dados)
            if caso.id in vistos:
                raise ErroCaso("id", f"id {caso.id!r} repetido (ja em {vistos[caso.id]})")
        except ErroCaso as erro:
            raise ErroCaso(erro.campo, erro.problema, arquivo.name) from erro
        vistos[caso.id] = arquivo.name
        if caso.id not in arquivados:
            casos.append(caso)
    return tuple(casos)


# --- roteiro do FakeLLM ---------------------------------------------------------------------------

_CHAVES_RESPOSTA = ("texto", "chamadas", "uso", "motivo_parada", "modelo", "erro")
_CHAVES_USO = ("modelo", "entrada", "saida", "cache_leitura", "cache_escrita")


def resposta_de_dict(dados: Mapping[str, Any], caminho: str = "resposta") -> RespostaRoteirizada:
    """Uma resposta do roteiro falso a partir do JSON: texto, chamadas de ferramenta, uso."""
    from app.application.llm import ErroLLM

    _sem_chaves_a_mais(dados, _CHAVES_RESPOSTA, f"{caminho}.")
    chamadas: list[ChamadaFerramenta] = []
    for i, c in enumerate(_lista(dados.get("chamadas", []), f"{caminho}.chamadas")):
        cc = f"{caminho}.chamadas[{i}]"
        d = _objeto(c, cc)
        _sem_chaves_a_mais(d, ("id", "nome", "entrada"), f"{cc}.")
        chamadas.append(
            ChamadaFerramenta(
                _texto(_obrigatorio(d, "id", f"{cc}."), f"{cc}.id"),
                _texto(_obrigatorio(d, "nome", f"{cc}."), f"{cc}.nome"),
                dict(_objeto(d.get("entrada", {}), f"{cc}.entrada")),
            )
        )
    texto = dados.get("texto", "")
    if not isinstance(texto, str):
        raise ErroCaso(f"{caminho}.texto", "esperado um texto")
    if not texto and not chamadas and "erro" not in dados:
        raise ErroCaso(caminho, "a resposta precisa de texto, chamadas ou erro")
    uso = None
    if dados.get("uso") is not None:
        u = _objeto(dados["uso"], f"{caminho}.uso")
        _sem_chaves_a_mais(u, _CHAVES_USO, f"{caminho}.uso.")
        uso = UsoTokens(
            str(u.get("modelo", "fake")),
            _inteiro(u.get("entrada", 0), f"{caminho}.uso.entrada"),
            _inteiro(u.get("saida", 0), f"{caminho}.uso.saida"),
            _inteiro(u.get("cache_leitura", 0), f"{caminho}.uso.cache_leitura"),
            _inteiro(u.get("cache_escrita", 0), f"{caminho}.uso.cache_escrita"),
        )
    return RespostaRoteirizada(
        texto=texto,
        chamadas=chamadas,
        uso=uso,
        motivo_parada=dados.get("motivo_parada"),
        modelo=str(dados.get("modelo", "fake")),
        erro=ErroLLM(str(dados["erro"])) if dados.get("erro") is not None else None,
    )


def resposta_para_dict(r: RespostaRoteirizada) -> dict[str, Any]:
    saida: dict[str, Any] = {}
    if r.texto:
        saida["texto"] = r.texto
    if r.chamadas:
        saida["chamadas"] = [{"id": c.id, "nome": c.nome, "entrada": c.entrada} for c in r.chamadas]
    if r.uso is not None:
        saida["uso"] = {
            "modelo": r.uso.modelo,
            "entrada": r.uso.entrada,
            "saida": r.uso.saida,
            "cache_leitura": r.uso.cache_leitura,
            "cache_escrita": r.uso.cache_escrita,
        }
    if r.motivo_parada:
        saida["motivo_parada"] = r.motivo_parada
    if r.modelo != "fake":
        saida["modelo"] = r.modelo
    if r.erro is not None:
        saida["erro"] = str(r.erro)
    return saida


def roteiro_do_caso(caso: CasoPasso) -> list[Roteiro]:
    """As respostas do modo falso, prontas para o `FakeLLM` (uma lista nova por execucao)."""
    return [resposta_de_dict(r) for r in caso.roteiro_fake]


# --- gravacao -------------------------------------------------------------------------------------


def caso_para_dict(caso: CasoPasso) -> dict[str, Any]:
    """O JSON do caso (o inverso de `carregar_caso`)."""
    a = caso.ambiente
    ambiente: dict[str, Any] = {
        "hoje": a.hoje.isoformat(),
        "hora": a.hora.isoformat(),
        "canal": a.canal.value,
    }
    for chave in ("perfil_loja", "config", "estoque", "perfil_atendimento"):
        valor = getattr(a, chave)
        if valor is not None:
            ambiente[chave] = valor if chave != "estoque" else list(valor)
    dados: dict[str, Any] = {
        "id": caso.id,
        "titulo": caso.titulo,
        "origem": caso.origem,
        "gravidade": caso.gravidade.value,
        "ambiente": ambiente,
        "historico": list(caso.historico),
        "estado": caso.estado,
        "entrada": list(caso.entrada),
        "checagens": [
            {"nome": c.nome, **({"params": dict(c.params)} if c.params else {})}
            for c in caso.checagens
        ],
        "rubrica": [{"id": c.id, "descricao": c.descricao} for c in caso.rubrica],
        "roteiro_fake": list(caso.roteiro_fake),
    }
    if caso.rubrica_sem_rapport:
        dados["rubrica_sem_rapport"] = [
            {"id": c.id, "descricao": c.descricao} for c in caso.rubrica_sem_rapport
        ]
    if caso.xfail is not None:
        dados["xfail"] = caso.xfail
    return dados


def hash_do_caso(caso: CasoPasso) -> str:
    """Identifica a versao do caso: `sha256:` + o hash do `caso_para_dict` canonico (chaves
    ordenadas, separadores compactos). Mudar o conteudo muda o hash; reformatar o JSON, nao."""
    canonico = json.dumps(caso_para_dict(caso), sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonico.encode("utf-8")).hexdigest()
