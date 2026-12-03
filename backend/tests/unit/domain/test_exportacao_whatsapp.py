"""Leitura e anonimizacao da conversa exportada do WhatsApp (M18, #179).

Todos os dados abaixo sao ficticios: nomes e telefones inventados.
"""

from __future__ import annotations

import pytest

from app.domain.exportacao_whatsapp import (
    ExportacaoInvalida,
    MensagemExportada,
    anonimizar,
    contar_mensagens_loja,
    participantes,
)

LRM = "‎"

ANDROID = (
    "12/05/2024 09:14 - As mensagens e ligações são protegidas com a criptografia de "
    "ponta a ponta.\n"
    "12/05/2024 09:15 - Maria Souza: Oi, boa tarde! Tem iPhone 15?\n"
    "12/05/2024 09:16 - Loja Exemplo: Olá, Maria! Tenho sim, 128GB.\n"
    "Posso te mandar as fotos?\n"
    "12/05/2024 09:17 - Maria Souza: Pode sim\n"
)

IOS = (
    f"{LRM}[12/05/2024, 09:15:10] Joana Lima: Oi, tem o 14?\n"
    f"{LRM}[12/05/2024, 09:16:02] Loja Exemplo: Tenho sim!\n"
    f"[12/05/2024, 09:17:30] Joana Lima: {LRM}<Mídia oculta>\n"
)


def _textos(msgs: tuple[MensagemExportada, ...]) -> list[str]:
    return [m.texto for m in msgs]


class TestParticipantes:
    def test_android_na_ordem_de_aparicao(self) -> None:
        assert participantes(ANDROID) == ("Maria Souza", "Loja Exemplo")

    def test_ios_na_ordem_de_aparicao(self) -> None:
        assert participantes(IOS) == ("Joana Lima", "Loja Exemplo")

    def test_data_com_ano_de_dois_digitos(self) -> None:
        texto = "12/05/24 09:15 - Ana: oi\n12/05/24 09:16 - Loja Exemplo: ola\n"
        assert participantes(texto) == ("Ana", "Loja Exemplo")

    def test_ios_com_ano_de_dois_digitos_e_hora_com_am_pm(self) -> None:
        texto = "[12/05/24, 9:15:10 PM] Ana: oi\n[12/05/24, 9:16:10 PM] Loja Exemplo: ola\n"
        assert participantes(texto) == ("Ana", "Loja Exemplo")

    def test_android_com_virgula_e_hora_12h(self) -> None:
        texto = "12/05/2024, 9:15 p. m. - Ana: oi\n12/05/2024, 9:16 p. m. - Loja Exemplo: ola\n"
        assert participantes(texto) == ("Ana", "Loja Exemplo")

    def test_nao_repete_nem_inclui_linha_de_sistema(self) -> None:
        texto = (
            "12/05/2024 09:14 - Ana criou o grupo\n"
            "12/05/2024 09:15 - Ana: oi\n"
            "12/05/2024 09:16 - Ana: oi de novo\n"
        )
        assert participantes(texto) == ("Ana",)

    def test_aviso_de_criptografia_do_ios_nao_vira_participante(self) -> None:
        texto = (
            f"{LRM}[12/05/2024, 09:14:00] Grupo Fantasia: {LRM}As mensagens e ligações são "
            "protegidas com a criptografia de ponta a ponta.\n"
            "[12/05/2024, 09:15:00] Ana: oi\n"
        )
        assert participantes(texto) == ("Ana",)

    def test_texto_sem_nenhuma_linha_no_formato_e_invalido(self) -> None:
        with pytest.raises(ExportacaoInvalida):
            participantes("isto nao e uma conversa exportada\nsegunda linha\n")

    def test_texto_vazio_e_invalido(self) -> None:
        with pytest.raises(ExportacaoInvalida):
            participantes("")

    def test_so_linhas_de_sistema_e_invalido(self) -> None:
        with pytest.raises(ExportacaoInvalida):
            participantes("12/05/2024 09:14 - Ana criou o grupo\n")


class TestAnonimizar:
    def test_autores_loja_e_cliente_e_multilinha(self) -> None:
        msgs = anonimizar(ANDROID, "Loja Exemplo")
        assert [m.autor for m in msgs] == ["cliente", "loja", "cliente"]
        assert msgs[1].texto == "Olá, Cliente! Tenho sim, [valor]GB.\nPosso te mandar as fotos?"

    def test_ios_ignora_caractere_invisivel_e_midia(self) -> None:
        msgs = anonimizar(IOS, "Loja Exemplo")
        assert _textos(msgs) == ["Oi, tem o 14?", "Tenho sim!"]

    def test_caso_do_criterio_de_aceite(self) -> None:
        texto = (
            "12/05/2024 09:15 - Maria: meu número é (11) 98765-4321, "
            "quanto fica o 15 por R$ 4.500?\n"
            "12/05/2024 09:16 - Loja X: Vou ver, Maria.\n"
        )
        saida = "\n".join(_textos(anonimizar(texto, "Loja X")))
        for proibido in ("Maria", "98765", "4321", "4.500", "R$"):
            assert proibido not in saida
        assert "quanto fica o 15" in saida

    def test_participante_da_loja_inexistente(self) -> None:
        with pytest.raises(ExportacaoInvalida):
            anonimizar(ANDROID, "Outra Loja")

    def test_texto_que_nao_e_export(self) -> None:
        with pytest.raises(ExportacaoInvalida):
            anonimizar("qualquer coisa", "Loja X")

    @pytest.mark.parametrize(
        "telefone",
        [
            "+55 11 98765-4321",
            "(11) 98765-4321",
            "11987654321",
            "5511987654321",
            "98765-4321",
            "987654321",
            "3333-4444",
            "11 3333 4444",
            "+5511987654321",
        ],
    )
    def test_telefones_em_varios_formatos(self, telefone: str) -> None:
        texto = (
            f"12/05/2024 09:15 - Ana: me liga em {telefone} hoje\n12/05/2024 09:16 - Loja X: ok\n"
        )
        saida = anonimizar(texto, "Loja X")[0].texto
        assert not any(c.isdigit() for c in saida)
        assert saida.startswith("me liga em ")
        assert saida.endswith(" hoje")

    @pytest.mark.parametrize(
        "valor",
        ["R$ 4.500", "R$4500", "r$ 4.500,00", "R$ 1.299,90", "R$ 3 mil", "R$4.500,00"],
    )
    def test_valores_em_reais(self, valor: str) -> None:
        texto = f"12/05/2024 09:15 - Ana: faz por {valor}?\n12/05/2024 09:16 - Loja X: ok\n"
        saida = anonimizar(texto, "Loja X")[0].texto
        assert saida == "faz por [valor]?"

    def test_numeros_de_tres_ou_mais_digitos_viram_valor(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: o de 256 por 4500 e 4.500 e 1,5 e 12\n"
            "12/05/2024 09:16 - Loja X: ok\n"
        )
        saida = anonimizar(texto, "Loja X")[0].texto
        assert saida == "o de [valor] por [valor] e [valor] e 1,5 e 12"

    def test_valor_dito_pela_loja_tambem_sai(self) -> None:
        texto = "12/05/2024 09:15 - Ana: oi\n12/05/2024 09:16 - Loja X: sai por R$ 3.200 no pix\n"
        assert anonimizar(texto, "Loja X")[1].texto == "sai por [valor] no pix"

    def test_nome_completo_e_primeiro_nome_do_cliente(self) -> None:
        texto = (
            "12/05/2024 09:15 - Maria Souza: oi, aqui é a Maria Souza\n"
            "12/05/2024 09:16 - Loja X: Oi maria! Dona MARIA, Souza confirmou?\n"
        )
        msgs = anonimizar(texto, "Loja X")
        assert msgs[0].texto == "oi, aqui é a Cliente"
        assert msgs[1].texto == "Oi Cliente! Dona Cliente, Souza confirmou?"

    def test_nome_com_acento_casa_sem_acento(self) -> None:
        texto = "12/05/2024 09:15 - João Pereira: oi\n12/05/2024 09:16 - Loja X: Fala, Joao!\n"
        assert anonimizar(texto, "Loja X")[1].texto == "Fala, Cliente!"

    def test_nome_nao_casa_no_meio_de_palavra(self) -> None:
        texto = "12/05/2024 09:15 - Ana: oi\n12/05/2024 09:16 - Loja X: Temos banana e Ana\n"
        assert anonimizar(texto, "Loja X")[1].texto == "Temos banana e Cliente"

    def test_nome_da_loja_nao_e_removido(self) -> None:
        texto = "12/05/2024 09:15 - Ana: oi\n12/05/2024 09:16 - Loja X: Aqui é a Loja X\n"
        assert anonimizar(texto, "Loja X")[1].texto == "Aqui é a Loja X"

    def test_cliente_identificado_so_por_telefone(self) -> None:
        texto = (
            "12/05/2024 09:15 - +55 11 98765-4321: oi\n"
            "12/05/2024 09:16 - Loja X: Falo com +55 11 98765-4321?\n"
        )
        msgs = anonimizar(texto, "Loja X")
        assert all(not any(c.isdigit() for c in m.texto) for m in msgs)

    def test_varios_clientes_no_mesmo_arquivo(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana Paula: oi\n"
            "12/05/2024 09:16 - Bruno Reis: oi tb\n"
            "12/05/2024 09:17 - Loja X: Oi Ana e Bruno!\n"
        )
        assert anonimizar(texto, "Loja X")[2].texto == "Oi Cliente e Cliente!"

    def test_email_sai(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: manda para ana.silva@exemplo.com.br por favor\n"
            "12/05/2024 09:16 - Loja X: ok\n"
        )
        saida = anonimizar(texto, "Loja X")[0].texto
        assert "@" not in saida and "exemplo" not in saida

    @pytest.mark.parametrize(
        "sistema",
        [
            "<Mídia oculta>",
            "<Media omitted>",
            "Mensagem apagada",
            "Você apagou esta mensagem",
            "Esta mensagem foi apagada",
            "imagem ocultada",
            "áudio omitido",
            "figurinha omitida",
            "IMG-20240512-WA0001.jpg (arquivo anexado)",
            "<anexado: 00000012-PHOTO-2024-05-12.jpg>",
            "Aguardando mensagem. Isso pode levar um tempo.",
        ],
    )
    def test_linhas_de_sistema_somem(self, sistema: str) -> None:
        texto = (
            f"12/05/2024 09:15 - Ana: {sistema}\n"
            "12/05/2024 09:16 - Loja X: Oi!\n"
            f"12/05/2024 09:17 - Loja X: {sistema}\n"
        )
        assert _textos(anonimizar(texto, "Loja X")) == ["Oi!"]

    def test_legenda_de_midia_continua(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: <Mídia oculta>\nolha esse aqui\n"
            "12/05/2024 09:16 - Loja X: lindo\n"
        )
        assert anonimizar(texto, "Loja X")[0].texto == "olha esse aqui"

    def test_marca_de_mensagem_editada_sai(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: oi tudo bem <Mensagem editada>\n"
            "12/05/2024 09:16 - Loja X: oi\n"
        )
        assert anonimizar(texto, "Loja X")[0].texto == "oi tudo bem"

    def test_aviso_de_criptografia_some(self) -> None:
        msgs = anonimizar(ANDROID, "Loja Exemplo")
        assert all("criptografia" not in m.texto for m in msgs)
        assert len(msgs) == 3

    def test_linha_de_sistema_sem_autor_nao_vira_continuacao(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: oi\n"
            "12/05/2024 09:16 - Ana saiu\n"
            "12/05/2024 09:17 - Loja X: oi\n"
        )
        assert _textos(anonimizar(texto, "Loja X")) == ["oi", "oi"]

    def test_quebra_de_linha_windows(self) -> None:
        texto = (
            "12/05/2024 09:15 - Ana: oi\r\n12/05/2024 09:16 - Loja X: tudo bem?\r\nposso ajudar\r\n"
        )
        assert anonimizar(texto, "Loja X")[1].texto == "tudo bem?\nposso ajudar"

    def test_prefixo_til_do_nome_em_grupo(self) -> None:
        texto = "12/05/2024 09:15 - ~ Ana: oi\n12/05/2024 09:16 - Loja X: oi Ana\n"
        assert participantes(texto) == ("Ana", "Loja X")
        assert anonimizar(texto, "Loja X")[1].texto == "oi Cliente"

    def test_mensagem_so_de_dado_sensivel_continua_existindo_como_marcador(self) -> None:
        texto = "12/05/2024 09:15 - Ana: R$ 4.500\n12/05/2024 09:16 - Loja X: ok\n"
        assert anonimizar(texto, "Loja X")[0].texto == "[valor]"

    def test_resultado_e_imutavel(self) -> None:
        msg = anonimizar(ANDROID, "Loja Exemplo")[0]
        with pytest.raises(AttributeError):
            msg.texto = "x"  # type: ignore[misc]


class TestContarMensagensLoja:
    def test_conta_so_as_da_loja(self) -> None:
        msgs = anonimizar(ANDROID, "Loja Exemplo")
        assert contar_mensagens_loja(msgs) == 1

    def test_vazio(self) -> None:
        assert contar_mensagens_loja(()) == 0

    def test_aviso_de_menos_de_20(self) -> None:
        msgs = tuple(MensagemExportada("loja", f"m{i}") for i in range(19))
        assert contar_mensagens_loja(msgs) < 20
